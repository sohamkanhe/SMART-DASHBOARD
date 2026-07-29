import csv
import json
import hashlib
import io
import math
import os
import re
import time
from datetime import datetime
from datetime import date as date_type
from decimal import Decimal
from typing import Any, Dict, List, Optional, TypedDict

import numpy as np
import pandas as pd
from flask import Flask, jsonify, request, send_file
from flask_cors import CORS
from sklearn.compose import make_column_transformer
from sklearn.cluster import KMeans
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LinearRegression, LogisticRegression
from sklearn.metrics import accuracy_score, mean_absolute_error
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, PolynomialFeatures, StandardScaler
from sklearn.tree import DecisionTreeClassifier, DecisionTreeRegressor

try:
    import mysql.connector
    from mysql.connector import errorcode
except ImportError:  # pragma: no cover - dependency is declared in requirements.txt
    mysql = None
    errorcode = None

try:
    from langchain_google_genai import ChatGoogleGenerativeAI
    from langchain_core.prompts import ChatPromptTemplate
    from langgraph.graph import END, StateGraph
except ImportError:  # pragma: no cover - dependency is declared in requirements.txt
    ChatGoogleGenerativeAI = None
    ChatPromptTemplate = None
    END = None
    StateGraph = None


app = Flask(__name__)
CORS(app)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
PRODUCTS_FILE = os.path.join(DATA_DIR, "Products.csv")
LEGACY_TRANSACTIONS_FILE = os.path.join(DATA_DIR, "Online Sales Data.csv")

MYSQL_HOST = os.getenv("MYSQL_HOST", "127.0.0.1")
MYSQL_PORT = int(os.getenv("MYSQL_PORT", "3306"))
MYSQL_DATABASE = os.getenv("MYSQL_DATABASE", "smart_dashboard")
MYSQL_USER = os.getenv("MYSQL_USER", "root")
MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD", "")
APP_PORT = int(os.getenv("PORT", "5001"))

PRODUCT_TABLE = "products"
TRANSACTION_TABLE = "transactions"
ASSISTANT_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
RAZORPAY_KEY_ID = os.getenv("RAZORPAY_KEY_ID", "")
RAZORPAY_KEY_SECRET = os.getenv("RAZORPAY_KEY_SECRET", "")
LLM_ENABLED = bool(ChatGoogleGenerativeAI and ChatPromptTemplate and StateGraph and GEMINI_API_KEY)


def _require_mysql():
    if mysql is None:
        raise RuntimeError(
            "mysql-connector-python is not installed. Install server/requirements.txt first."
        )


def get_connection(database=True):
    _require_mysql()
    kwargs = {
        "host": MYSQL_HOST,
        "port": MYSQL_PORT,
        "user": MYSQL_USER,
        "password": MYSQL_PASSWORD,
        "autocommit": False,
    }
    if database:
        kwargs["database"] = MYSQL_DATABASE
    return mysql.connector.connect(**kwargs)


def get_connection_with_retry(database=True, attempts=15, delay=2):
    last_error = None
    for _ in range(attempts):
        try:
            return get_connection(database=database)
        except Exception as exc:
            last_error = exc
            time.sleep(delay)
    raise RuntimeError(f"Failed to connect to MySQL after retries: {last_error}")


def ensure_database():
    _require_mysql()
    last_error = None
    for _ in range(15):
        try:
            connection = mysql.connector.connect(
                host=MYSQL_HOST,
                port=MYSQL_PORT,
                user=MYSQL_USER,
                password=MYSQL_PASSWORD,
                autocommit=True,
            )
            cursor = connection.cursor()
            cursor.execute(f"CREATE DATABASE IF NOT EXISTS `{MYSQL_DATABASE}`")
            cursor.close()
            connection.close()
            return
        except Exception as exc:
            last_error = exc
            time.sleep(2)
    raise RuntimeError(f"Failed to initialize MySQL database: {last_error}")


def get_llm():
    if not LLM_ENABLED:
        return None
    return ChatGoogleGenerativeAI(
        model=ASSISTANT_MODEL,
        google_api_key=GEMINI_API_KEY,
        temperature=0,
    )


def ensure_inventory_columns(cursor):
    # Keep older databases compatible when new inventory fields are added.
    try:
        cursor.execute(
            f"ALTER TABLE `{PRODUCT_TABLE}` ADD COLUMN stock_quantity INT NOT NULL DEFAULT 0"
        )
    except Exception:
        pass


def ensure_transaction_columns(cursor):
    # Keep older databases compatible when new customer fields are added.
    try:
        cursor.execute(
            f"ALTER TABLE `{TRANSACTION_TABLE}` ADD COLUMN customer_name VARCHAR(255) NULL AFTER payment_method"
        )
    except Exception:
        pass


def ensure_product_indexes(cursor):
    for index_sql in [
        f"CREATE INDEX idx_products_category ON `{PRODUCT_TABLE}` (product_category)",
        f"CREATE INDEX idx_products_name ON `{PRODUCT_TABLE}` (product_name)",
    ]:
        try:
            cursor.execute(index_sql)
        except Exception:
            pass


def ensure_tables():
    ensure_database()
    connection = get_connection_with_retry()
    cursor = connection.cursor()
    cursor.execute(
        f"""
        CREATE TABLE IF NOT EXISTS `{PRODUCT_TABLE}` (
            id INT AUTO_INCREMENT PRIMARY KEY,
            product_name VARCHAR(255) NOT NULL UNIQUE,
            product_category VARCHAR(120) NOT NULL,
            unit_price DECIMAL(10, 2) NOT NULL,
            stock_quantity INT NOT NULL DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    ensure_inventory_columns(cursor)
    cursor.execute(
        f"""
        CREATE TABLE IF NOT EXISTS `{TRANSACTION_TABLE}` (
            id INT AUTO_INCREMENT PRIMARY KEY,
            transaction_date DATE NOT NULL,
            product_category VARCHAR(120) NOT NULL,
            product_name VARCHAR(255) NOT NULL,
            units_sold INT NOT NULL DEFAULT 1,
            unit_price DECIMAL(10, 2) NOT NULL,
            total_revenue DECIMAL(12, 2) NOT NULL,
            payment_method VARCHAR(80) NOT NULL,
            customer_name VARCHAR(255) NULL,
            customer_phone VARCHAR(40) NULL,
            customer_email VARCHAR(255) NULL,
            transaction_note TEXT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
        )
        """
    )
    for index_sql in [
        f"CREATE INDEX idx_transactions_customer_phone ON `{TRANSACTION_TABLE}` (customer_phone)",
        f"CREATE INDEX idx_transactions_customer_email ON `{TRANSACTION_TABLE}` (customer_email)",
        f"CREATE INDEX idx_transactions_customer_name ON `{TRANSACTION_TABLE}` (customer_name)",
    ]:
        try:
            cursor.execute(index_sql)
        except Exception:
            pass
    ensure_product_indexes(cursor)
    ensure_transaction_columns(cursor)
    connection.commit()
    cursor.close()
    connection.close()


def read_csv_frame(path):
    if not os.path.exists(path):
        return pd.DataFrame()
    try:
        return pd.read_csv(path, on_bad_lines="skip")
    except pd.errors.EmptyDataError:
        return pd.DataFrame()


def seed_products():
    if not os.path.exists(PRODUCTS_FILE):
        return
    frame = read_csv_frame(PRODUCTS_FILE)
    if frame.empty:
        return

    frame = frame.rename(columns=lambda c: str(c).strip())
    expected = {"ProductName", "ProductCategory", "UnitPrice"}
    if not expected.issubset(frame.columns):
        return

    connection = get_connection_with_retry()
    cursor = connection.cursor()
    cursor.execute(f"SELECT COUNT(*) FROM `{PRODUCT_TABLE}`")
    (count,) = cursor.fetchone()
    if count > 0:
        cursor.close()
        connection.close()
        return

    rows = []
    for _, row in frame.iterrows():
        rows.append(
            (
                str(row["ProductName"]).strip(),
                str(row["ProductCategory"]).strip(),
                float(row["UnitPrice"]),
                0,
            )
        )

    cursor.executemany(
        f"""
        INSERT INTO `{PRODUCT_TABLE}` (product_name, product_category, unit_price, stock_quantity)
        VALUES (%s, %s, %s, %s)
        """,
        rows,
    )
    connection.commit()
    cursor.close()
    connection.close()


def seed_legacy_transactions():
    if not os.path.exists(LEGACY_TRANSACTIONS_FILE):
        return
    frame = read_csv_frame(LEGACY_TRANSACTIONS_FILE)
    if frame.empty:
        return

    frame.columns = [str(column).replace(" ", "") for column in frame.columns]
    required = {
        "TransactionID",
        "Date",
        "ProductCategory",
        "ProductName",
        "UnitsSold",
        "UnitPrice",
        "TotalRevenue",
        "PaymentMethod",
    }
    if not required.issubset(set(frame.columns)):
        return

    connection = get_connection_with_retry()
    cursor = connection.cursor()
    cursor.execute(f"SELECT COUNT(*) FROM `{TRANSACTION_TABLE}`")
    (count,) = cursor.fetchone()
    if count > 0:
        cursor.close()
        connection.close()
        return

    # Pool of 25 synthetic recurring customers to simulate realistic repeat purchases
    customer_pool = [
        ("Aarav Sharma", "+91 98765 43210", "aarav.sharma@example.com"),
        ("Priya Patel", "+91 98230 11223", "priya.patel@example.com"),
        ("Rahul Verma", "+91 99112 33445", "rahul.verma@example.com"),
        ("Ananya Iyer", "+91 97445 66778", "ananya.iyer@example.com"),
        ("Vikram Malhotra", "+91 98334 55667", "vikram.m@example.com"),
        ("Sneha Kulkarni", "+91 96554 77889", "sneha.k@example.com"),
        ("Rohan Gupta", "+91 99887 11223", "rohan.gupta@example.com"),
        ("Kavya Joshi", "+91 97112 44556", "kavya.j@example.com"),
        ("Siddharth Nair", "+91 98990 12345", "sid.nair@example.com"),
        ("Neha Reddy", "+91 96223 34455", "neha.reddy@example.com"),
        ("Amitabh Sen", "+91 95443 22110", "amitabh.sen@example.com"),
        ("Pooja Choudhury", "+91 98776 54321", "pooja.c@example.com"),
        ("Karan Mehta", "+91 99001 12233", "karan.mehta@example.com"),
        ("Riya Deshmukh", "+91 97889 01234", "riya.d@example.com"),
        ("Devendra Rao", "+91 96112 23344", "dev.rao@example.com"),
        ("Tanvi Saxena", "+91 95223 44556", "tanvi.s@example.com"),
        ("Manish Kapoor", "+91 98445 66778", "manish.k@example.com"),
        ("Shreya Mishra", "+91 99334 55667", "shreya.m@example.com"),
        ("Varun Singhania", "+91 97556 77889", "varun.s@example.com"),
        ("Deepika Agarwal", "+91 96667 88990", "deepika.a@example.com"),
        ("Arjun Bajaj", "+91 95778 99001", "arjun.b@example.com"),
        ("Meera Chatterjee", "+91 98889 00112", "meera.c@example.com"),
        ("Aditya Roy", "+91 99990 11223", "aditya.roy@example.com"),
        ("Isha Tripathi", "+91 97001 22334", "isha.t@example.com"),
        ("Nikhil Bhat", "+91 96112 33445", "nikhil.b@example.com"),
    ]

    import random
    rng = random.Random(42)  # Deterministic seed for reproducible seeding

    rows = []
    for i, (_, row) in enumerate(frame.iterrows()):
        # Assign customers with varying purchase frequencies (some frequent, some occasional)
        # Weighted selection to create a natural Pareto distribution of customer value
        cust = rng.choices(customer_pool, weights=[10, 8, 7, 6, 5] + [1]*20)[0]
        
        rows.append(
            (
                datetime.strptime(str(row["Date"]), "%d/%m/%Y").date()
                if str(row["Date"]).strip()
                else datetime.utcnow().date(),
                str(row["ProductCategory"]).strip(),
                str(row["ProductName"]).strip(),
                int(row["UnitsSold"]),
                float(row["UnitPrice"]),
                float(row["TotalRevenue"]),
                str(row["PaymentMethod"]).strip(),
                cust[0],
                cust[1],
                cust[2],
                f"Automated order #{i + 10001}",
            )
        )

    cursor.executemany(
        f"""
        INSERT INTO `{TRANSACTION_TABLE}`
        (transaction_date, product_category, product_name, units_sold, unit_price, total_revenue,
         payment_method, customer_name, customer_phone, customer_email, transaction_note)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        rows,
    )
    connection.commit()
    cursor.close()
    connection.close()


def initialize_app_data():
    ensure_tables()
    seed_products()
    seed_legacy_transactions()
    ensure_assistant_index()


def fetch_products():
    connection = get_connection_with_retry()
    cursor = connection.cursor(dictionary=True)
    cursor.execute(
        f"""
        SELECT id, product_name, product_category, unit_price, stock_quantity
        FROM `{PRODUCT_TABLE}`
        ORDER BY product_category, product_name
        """
    )
    rows = cursor.fetchall()
    cursor.close()
    connection.close()
    return [
        {
            "id": row["id"],
            "ProductName": row["product_name"],
            "ProductCategory": row["product_category"],
            "UnitPrice": float(row["unit_price"]),
            "StockQuantity": int(row["stock_quantity"]),
        }
        for row in rows
    ]


def _normalize_transaction_row(row):
    transaction_date = row["transaction_date"]
    if hasattr(transaction_date, "strftime"):
        date_value = transaction_date.strftime("%d/%m/%Y")
    else:
        date_value = str(transaction_date)

    return {
        "Transaction ID": row["id"],
        "Date": date_value,
        "Product Category": row["product_category"],
        "Product Name": row["product_name"],
        "Units Sold": int(row["units_sold"]),
        "Unit Price": float(row["unit_price"]),
        "Total Revenue": float(row["total_revenue"]),
        "Payment Method": row["payment_method"],
        "Customer Name": row["customer_name"],
        "Customer Phone": row["customer_phone"],
        "Customer Email": row["customer_email"],
        "Transaction Note": row["transaction_note"],
    }


def fetch_transactions(filters=None):
    filters = filters or {}
    query = [
        f"""
        SELECT id, transaction_date, product_category, product_name, units_sold, unit_price,
               total_revenue, payment_method, customer_name, customer_phone, customer_email, transaction_note
        FROM `{TRANSACTION_TABLE}`
        WHERE 1 = 1
        """
    ]
    params = []
    if filters.get("customer_name"):
        query.append(" AND customer_name LIKE %s")
        params.append(f"%{filters['customer_name']}%")
    if filters.get("customer_phone"):
        query.append(" AND customer_phone LIKE %s")
        params.append(f"%{filters['customer_phone']}%")
    if filters.get("customer_email"):
        query.append(" AND customer_email LIKE %s")
        params.append(f"%{filters['customer_email']}%")
    if filters.get("product_name"):
        query.append(" AND product_name LIKE %s")
        params.append(f"%{filters['product_name']}%")
    if filters.get("product_category"):
        query.append(" AND product_category LIKE %s")
        params.append(f"%{filters['product_category']}%")
    query.append(" ORDER BY transaction_date DESC, id DESC")

    connection = get_connection_with_retry()
    cursor = connection.cursor(dictionary=True)
    cursor.execute("".join(query), params)
    rows = cursor.fetchall()
    cursor.close()
    connection.close()
    return [_normalize_transaction_row(row) for row in rows]


def transaction_count():
    connection = get_connection_with_retry()
    cursor = connection.cursor()
    cursor.execute(f"SELECT COUNT(*) FROM `{TRANSACTION_TABLE}`")
    (count,) = cursor.fetchone()
    cursor.close()
    connection.close()
    return count


def ensure_assistant_index():
    # Legacy no-op kept for startup compatibility.
    return None


def normalize_product_row(row):
    return {
        "Product ID": int(row["id"]),
        "ProductName": row["product_name"],
        "ProductCategory": row["product_category"],
        "UnitPrice": float(row["unit_price"]),
        "StockQuantity": int(row["stock_quantity"]),
    }


def create_product(payload):
    product_name = (payload.get("ProductName") or payload.get("product_name") or "").strip()
    product_category = (payload.get("ProductCategory") or payload.get("product_category") or "").strip()
    unit_price = payload.get("UnitPrice", payload.get("unit_price"))
    stock_quantity = payload.get("StockQuantity", payload.get("stock_quantity", 0))
    if not product_name or not product_category or unit_price in [None, ""]:
        raise ValueError("ProductName, ProductCategory, and UnitPrice are required.")

    connection = get_connection_with_retry()
    cursor = connection.cursor()
    cursor.execute(
        f"""
        INSERT INTO `{PRODUCT_TABLE}` (product_name, product_category, unit_price, stock_quantity)
        VALUES (%s, %s, %s, %s)
        """,
        (product_name, product_category, float(unit_price), int(stock_quantity)),
    )
    connection.commit()
    product_id = cursor.lastrowid
    cursor.close()
    connection.close()
    return product_id


def update_product(product_id, payload):
    fields = []
    values = []
    mapping = {
        "ProductName": "product_name",
        "product_name": "product_name",
        "ProductCategory": "product_category",
        "product_category": "product_category",
        "UnitPrice": "unit_price",
        "unit_price": "unit_price",
        "StockQuantity": "stock_quantity",
        "stock_quantity": "stock_quantity",
    }
    for key, column in mapping.items():
        if key in payload and payload[key] not in [None, ""]:
            value = payload[key]
            if column == "unit_price":
                value = float(value)
            elif column == "stock_quantity":
                value = int(value)
            else:
                value = str(value).strip()
            fields.append(f"{column} = %s")
            values.append(value)
    if not fields:
        raise ValueError("No fields provided to update.")

    values.append(product_id)
    connection = get_connection_with_retry()
    cursor = connection.cursor()
    cursor.execute(
        f"""
        UPDATE `{PRODUCT_TABLE}`
        SET {", ".join(fields)}
        WHERE id = %s
        """,
        tuple(values),
    )
    connection.commit()
    cursor.close()
    connection.close()


def delete_product(product_id):
    connection = get_connection_with_retry()
    cursor = connection.cursor()
    cursor.execute(f"DELETE FROM `{PRODUCT_TABLE}` WHERE id = %s", (product_id,))
    connection.commit()
    cursor.close()
    connection.close()


def fetch_products_list(search=None):
    connection = get_connection_with_retry()
    cursor = connection.cursor(dictionary=True)
    query = f"""
        SELECT id, product_name, product_category, unit_price, stock_quantity
        FROM `{PRODUCT_TABLE}`
    """
    params = []
    if search:
        query += " WHERE product_name LIKE %s OR product_category LIKE %s"
        params.extend([f"%{search}%", f"%{search}%"])
    query += " ORDER BY product_category, product_name"
    cursor.execute(query, params)
    rows = cursor.fetchall()
    cursor.close()
    connection.close()
    return [normalize_product_row(row) for row in rows]


class AssistantState(TypedDict, total=False):
    question: str
    sql: str
    rows: List[Dict[str, Any]]
    columns: List[str]
    answer: str
    error: str


def build_schema_summary():
    return (
        "products(id, product_name, product_category, unit_price, stock_quantity) and "
        "transactions(id, transaction_date, product_category, product_name, units_sold, "
        "unit_price, total_revenue, payment_method, customer_name, customer_phone, customer_email, transaction_note)"
    )


def parse_json_from_model(content):
    text = content.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1]
        if text.endswith("```"):
            text = text.rsplit("\n", 1)[0]
    return json.loads(text)


def fallback_sql(question):
    lowered = question.lower()
    match = re.search(r"\b(\d+)\b", lowered)
    limit = int(match.group(1)) if match else 20
    if any(word in lowered for word in ["inventory", "product", "stock", "category", "price"]):
        return (
            "SELECT id, product_name, product_category, unit_price, stock_quantity "
            "FROM products ORDER BY product_category, product_name "
            f"LIMIT {limit}"
        )
    if any(word in lowered for word in ["customer", "phone", "email"]):
        return (
            "SELECT id, transaction_date, product_name, customer_name, customer_phone, customer_email, total_revenue "
            "FROM transactions ORDER BY transaction_date DESC "
            f"LIMIT {limit}"
        )
    return (
        "SELECT id, transaction_date, product_name, product_category, units_sold, customer_name, total_revenue "
        "FROM transactions ORDER BY transaction_date DESC "
        f"LIMIT {limit}"
    )


def sanitize_sql(sql):
    cleaned = sql.strip().rstrip(";")
    lowered = cleaned.lower()
    blocked = [" insert ", " update ", " delete ", " drop ", " alter ", " truncate ", " create ", " replace "]
    if not (lowered.startswith("select") or lowered.startswith("with")):
        raise ValueError("Only read-only SQL is allowed.")
    if any(token in f" {lowered} " for token in blocked):
        raise ValueError("Only read-only SQL is allowed.")
    if " limit " not in lowered:
        cleaned = f"{cleaned} LIMIT 50"
    return cleaned


def run_sql_query(sql):
    connection = get_connection_with_retry()
    cursor = connection.cursor(dictionary=True)
    cursor.execute(sql)
    rows = cursor.fetchall()
    columns = list(cursor.column_names or [])
    cursor.close()
    connection.close()
    return rows, columns


def make_json_safe(value):
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(value, date_type):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, float) and math.isnan(value):
        return None
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, np.floating):
        return float(value)
    return value


def serialize_rows(rows):
    return [
        {key: make_json_safe(value) for key, value in row.items()}
        for row in rows
    ]


def generate_sql_node(state: AssistantState) -> AssistantState:
    question = state["question"]
    llm = get_llm()
    if llm is None:
        sql = fallback_sql(question)
        return {"question": question, "sql": sql}

    prompt = ChatPromptTemplate.from_messages(
        [
            (
                "system",
                "You are a MySQL expert. Generate a single read-only SQL query for the schema: "
                "{schema}. Only use SELECT statements. Return JSON with keys sql and note. "
                "Use MySQL syntax. Prefer concise queries with LIMIT 50 unless the user asks for a count or aggregate. "
                "If the user asks about inventory, use the products table. If the user asks about sales, customers, or transactions, use the transactions table.",
            ),
            ("human", "{question}"),
        ]
    )
    try:
        response = llm.invoke(prompt.format_messages(question=question, schema=build_schema_summary()))
        content = response.content if hasattr(response, "content") else str(response)
        try:
            data = parse_json_from_model(content)
            sql = data.get("sql") if isinstance(data, dict) else None
        except Exception:
            # Match code blocks or SELECT/WITH statements if JSON parsing fails
            match = re.search(r"```(?:sql)?\s*(SELECT|WITH[\s\S]+?)```", content, re.IGNORECASE)
            if match:
                sql = match.group(1).strip()
            else:
                raw_match = re.search(r"\b(SELECT|WITH)\b[\s\S]+", content, re.IGNORECASE)
                sql = raw_match.group(0).strip() if raw_match else None
        if not sql:
            sql = fallback_sql(question)
    except Exception as exc:
        err_str = str(exc)
        if "RESOURCE_EXHAUSTED" in err_str or "429" in err_str:
            raise RuntimeError(
                "Gemini API quota exceeded. Please wait a moment and try again, or upgrade your Gemini API plan."
            ) from exc
        sql = fallback_sql(question)
    return {"question": question, "sql": sql}


def execute_sql_node(state: AssistantState) -> AssistantState:
    try:
        sql = sanitize_sql(state["sql"])
        rows, columns = run_sql_query(sql)
        return {"question": state["question"], "sql": sql, "rows": rows, "columns": columns}
    except Exception as exc:
        return {"question": state["question"], "sql": state.get("sql", ""), "error": str(exc)}


def summarize_node(state: AssistantState) -> AssistantState:
    if state.get("error"):
        return state

    rows = state.get("rows", [])
    sql = state.get("sql", "")
    question = state["question"]
    llm = get_llm()
    if llm is None:
        if not rows:
            answer = "No matching rows were found."
        else:
            preview = serialize_rows(rows[:5])
            answer = f"Returned {len(rows)} row(s). First rows: {preview}"
        return {**state, "answer": answer}

    prompt = ChatPromptTemplate.from_messages(
        [
            (
                "system",
                "You answer business questions from MySQL query results. Be concise, clear, and accurate.",
            ),
            (
                "human",
                "Question: {question}\nSQL: {sql}\nRows: {rows}\nGive a short helpful answer and mention if the result is empty.",
            ),
        ]
    )
    try:
        response = llm.invoke(prompt.format_messages(question=question, sql=sql, rows=json.dumps(rows[:20], default=str)))
        answer = response.content.strip() if hasattr(response, "content") else str(response).strip()
    except Exception as exc:
        err_str = str(exc)
        if "RESOURCE_EXHAUSTED" in err_str or "429" in err_str:
            raise RuntimeError(
                "Gemini API quota exceeded. Please wait a moment and try again, or upgrade your Gemini API plan."
            ) from exc
        if not rows:
            answer = "No matching rows were found."
        else:
            preview = serialize_rows(rows[:5])
            answer = f"Returned {len(rows)} row(s). First rows: {preview}"
    return {**state, "answer": answer}


def build_assistant_graph():
    if StateGraph is None:
        return None
    graph = StateGraph(AssistantState)
    graph.add_node("generate_sql", generate_sql_node)
    graph.add_node("execute_sql", execute_sql_node)
    graph.add_node("summarize", summarize_node)
    graph.set_entry_point("generate_sql")
    graph.add_edge("generate_sql", "execute_sql")
    graph.add_edge("execute_sql", "summarize")
    graph.add_edge("summarize", END)
    return graph.compile()


ASSISTANT_GRAPH = build_assistant_graph()


def answer_question(question):
    if ASSISTANT_GRAPH is None:
        sql = sanitize_sql(fallback_sql(question))
        rows, columns = run_sql_query(sql)
        safe_rows = serialize_rows(rows)
        return {
            "question": question,
            "sql": sql,
            "rows": safe_rows,
            "columns": columns,
            "answer": f"Returned {len(rows)} row(s) using a fallback SQL path. First rows: {safe_rows[:5]}",
        }
    result = ASSISTANT_GRAPH.invoke({"question": question})
    if result.get("error"):
        return {
            "question": question,
            "sql": result.get("sql", ""),
            "rows": [],
            "columns": [],
            "answer": result["error"],
            "error": result["error"],
        }
    result["rows"] = serialize_rows(result.get("rows", []))
    return result


@app.route("/api/health", methods=["GET"])
def health_check():
    return jsonify({"status": "ok"})


@app.route("/api/config", methods=["GET"])
def get_public_config():
    return jsonify(
        {
            "geminiConfigured": bool(GEMINI_API_KEY),
            "razorpayConfigured": bool(RAZORPAY_KEY_ID),
            "razorpayKeyId": RAZORPAY_KEY_ID,
        }
    )


@app.route("/api/products", methods=["GET"])
def get_products():
    try:
        search = request.args.get("q", "").strip()
        return jsonify(fetch_products_list(search or None))
    except Exception as exc:
        return jsonify({"error": f"Failed to load products: {exc}"}), 500


@app.route("/api/inventory/products", methods=["GET"])
def get_inventory_products():
    try:
        search = request.args.get("q", "").strip()
        return jsonify(fetch_products_list(search or None))
    except Exception as exc:
        return jsonify({"error": f"Failed to load inventory: {exc}"}), 500


@app.route("/api/inventory/products", methods=["POST"])
def create_inventory_product():
    try:
        payload = request.get_json(force=True)
        product_id = create_product(payload)
        return jsonify({"message": "Product created successfully.", "productId": product_id}), 201
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception as exc:
        return jsonify({"error": f"Failed to create product: {exc}"}), 500


@app.route("/api/inventory/products/<int:product_id>", methods=["PUT"])
def edit_inventory_product(product_id):
    try:
        payload = request.get_json(force=True)
        update_product(product_id, payload)
        return jsonify({"message": "Product updated successfully."})
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception as exc:
        return jsonify({"error": f"Failed to update product: {exc}"}), 500


@app.route("/api/inventory/products/<int:product_id>", methods=["DELETE"])
def remove_inventory_product(product_id):
    try:
        delete_product(product_id)
        return jsonify({"message": "Product deleted successfully."})
    except Exception as exc:
        return jsonify({"error": f"Failed to delete product: {exc}"}), 500


@app.route("/api/transactions", methods=["GET"])
def get_transactions():
    try:
        filters = {
            "customer_name": request.args.get("customerName", "").strip(),
            "customer_phone": request.args.get("customerPhone", "").strip(),
            "customer_email": request.args.get("customerEmail", "").strip(),
            "product_name": request.args.get("productName", "").strip(),
            "product_category": request.args.get("productCategory", "").strip(),
        }
        rows = fetch_transactions(filters)
        return jsonify(rows)
    except Exception as exc:
        return jsonify({"error": f"Failed to load transactions: {exc}"}), 500


@app.route("/api/transactions/export", methods=["GET"])
def export_transactions():
    try:
        filters = {
            "customer_name": request.args.get("customerName", "").strip(),
            "customer_phone": request.args.get("customerPhone", "").strip(),
            "customer_email": request.args.get("customerEmail", "").strip(),
            "product_name": request.args.get("productName", "").strip(),
            "product_category": request.args.get("productCategory", "").strip(),
        }
        rows = fetch_transactions(filters)
        output = io.StringIO()
        writer = csv.DictWriter(
            output,
            fieldnames=[
                "Transaction ID",
                "Date",
                "Product Category",
                "Product Name",
                "Units Sold",
                "Unit Price",
                "Total Revenue",
                "Payment Method",
                "Customer Name",
                "Customer Phone",
                "Customer Email",
                "Transaction Note",
            ],
        )
        writer.writeheader()
        writer.writerows(rows)
        output.seek(0)
        return send_file(
            io.BytesIO(output.getvalue().encode("utf-8")),
            mimetype="text/csv",
            as_attachment=True,
            download_name="transactions.csv",
        )
    except Exception as exc:
        return jsonify({"error": f"Failed to export transactions: {exc}"}), 500


@app.route("/api/transactions", methods=["POST"])
def add_transaction():
    try:
        payload = request.get_json(force=True)
        required_fields = ["ProductCategory", "ProductName", "UnitPrice", "PaymentMethod"]
        missing_fields = [
            field for field in required_fields if field not in payload or payload[field] in [None, ""]
        ]
        if missing_fields:
            return (
                jsonify({"error": f"Missing required fields: {', '.join(missing_fields)}"}),
                400,
            )

        units_sold = int(payload.get("UnitsSold", 1))
        unit_price = float(payload["UnitPrice"])
        total_revenue = round(unit_price * units_sold, 2)
        transaction_date = payload.get("Date")
        customer_name = payload.get("CustomerName") or None
        if transaction_date:
            parsed_date = datetime.strptime(transaction_date, "%d/%m/%Y").date()
        else:
            parsed_date = datetime.now().date()

        connection = get_connection_with_retry()
        cursor = connection.cursor()
        cursor.execute(
            f"""
            INSERT INTO `{TRANSACTION_TABLE}`
            (transaction_date, product_category, product_name, units_sold, unit_price, total_revenue,
             payment_method, customer_name, customer_phone, customer_email, transaction_note)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                parsed_date,
                payload["ProductCategory"],
                payload["ProductName"],
                units_sold,
                unit_price,
                total_revenue,
                payload["PaymentMethod"],
                customer_name,
                payload.get("CustomerPhone") or None,
                payload.get("CustomerEmail") or None,
                payload.get("TransactionNote") or None,
            ),
        )
        connection.commit()
        new_id = cursor.lastrowid
        cursor.close()
        connection.close()

        return (
            jsonify(
                {
                    "Transaction ID": new_id,
                    "Date": parsed_date.strftime("%d/%m/%Y"),
                    "Product Category": payload["ProductCategory"],
                    "Product Name": payload["ProductName"],
                    "Units Sold": units_sold,
                    "Unit Price": unit_price,
                    "Total Revenue": total_revenue,
                    "Payment Method": payload["PaymentMethod"],
                    "Customer Name": customer_name,
                    "Customer Phone": payload.get("CustomerPhone") or None,
                    "Customer Email": payload.get("CustomerEmail") or None,
                    "Transaction Note": payload.get("TransactionNote") or None,
                }
            ),
            201,
        )
    except ValueError as exc:
        return jsonify({"error": f"Invalid data format: {exc}"}), 400
    except Exception as exc:
        return jsonify({"error": f"Backend Error: {exc}"}), 500


@app.route("/api/transactions/<int:transaction_id>", methods=["PUT"])
def update_transaction(transaction_id):
    try:
        payload = request.get_json(force=True)
        existing_rows = fetch_transactions()
        current = next(
            (row for row in existing_rows if row["Transaction ID"] == transaction_id),
            None,
        )
        if current is None:
            return jsonify({"error": "Transaction not found."}), 404

        updated_product_category = payload.get("Product Category", current["Product Category"])
        updated_product_name = payload.get("Product Name", current["Product Name"])
        updated_units_sold = int(payload.get("Units Sold", current["Units Sold"]))
        updated_unit_price = float(payload.get("Unit Price", current["Unit Price"]))
        updated_total_revenue = round(
            float(payload.get("Total Revenue", updated_unit_price * updated_units_sold)), 2
        )
        updated_payment_method = payload.get("Payment Method", current["Payment Method"])
        updated_customer_name = payload.get("Customer Name", current["Customer Name"])
        updated_phone = payload.get("Customer Phone", current["Customer Phone"])
        updated_email = payload.get("Customer Email", current["Customer Email"])
        updated_note = payload.get("Transaction Note", current["Transaction Note"])
        updated_date = payload.get("Date", current["Date"])
        parsed_date = datetime.strptime(updated_date, "%d/%m/%Y").date()

        connection = get_connection_with_retry()
        cursor = connection.cursor()
        cursor.execute(
            f"""
            UPDATE `{TRANSACTION_TABLE}`
            SET transaction_date = %s,
                product_category = %s,
                product_name = %s,
                units_sold = %s,
                unit_price = %s,
                total_revenue = %s,
                payment_method = %s,
                customer_name = %s,
                customer_phone = %s,
                customer_email = %s,
                transaction_note = %s
            WHERE id = %s
            """,
            (
                parsed_date,
                updated_product_category,
                updated_product_name,
                updated_units_sold,
                updated_unit_price,
                updated_total_revenue,
                updated_payment_method,
                updated_customer_name or None,
                updated_phone or None,
                updated_email or None,
                updated_note or None,
                transaction_id,
            ),
        )
        connection.commit()
        cursor.close()
        connection.close()
        return jsonify({"message": "Transaction updated successfully."})
    except ValueError as exc:
        return jsonify({"error": f"Invalid data format: {exc}"}), 400
    except Exception as exc:
        return jsonify({"error": f"Backend Error: {exc}"}), 500


@app.route("/api/transactions/<int:transaction_id>", methods=["DELETE"])
def delete_transaction(transaction_id):
    try:
        connection = get_connection_with_retry()
        cursor = connection.cursor()
        cursor.execute(f"DELETE FROM `{TRANSACTION_TABLE}` WHERE id = %s", (transaction_id,))
        connection.commit()
        cursor.close()
        connection.close()
        return jsonify({"message": "Transaction deleted successfully."})
    except Exception as exc:
        return jsonify({"error": f"Backend Error: {exc}"}), 500


@app.route("/api/customers", methods=["GET"])
def list_customers():
    try:
        search = request.args.get("q", "").strip()
        connection = get_connection_with_retry()
        cursor = connection.cursor(dictionary=True)
        query = f"""
            SELECT
                customer_name,
                COUNT(*) AS transaction_count,
                COUNT(DISTINCT customer_phone) AS phone_count,
                COUNT(DISTINCT customer_email) AS email_count,
                GROUP_CONCAT(DISTINCT customer_phone ORDER BY customer_phone SEPARATOR ', ') AS phones,
                GROUP_CONCAT(DISTINCT customer_email ORDER BY customer_email SEPARATOR ', ') AS emails,
                SUM(total_revenue) AS total_revenue,
                MAX(transaction_date) AS last_transaction_date
            FROM `{TRANSACTION_TABLE}`
            WHERE customer_name IS NOT NULL AND customer_name <> ''
        """
        params = []
        if search:
            query += " AND customer_name LIKE %s"
            params.append(f"%{search}%")
        query += " GROUP BY customer_name ORDER BY transaction_count DESC, customer_name ASC"
        cursor.execute(query, params)
        rows = cursor.fetchall()
        cursor.close()
        connection.close()
        return jsonify(
            [
                {
                    "customerName": row["customer_name"],
                    "transactionCount": int(row["transaction_count"]),
                    "phoneCount": int(row["phone_count"]),
                    "emailCount": int(row["email_count"]),
                    "phones": [item for item in (row["phones"] or "").split(", ") if item and item != "None"],
                    "emails": [item for item in (row["emails"] or "").split(", ") if item and item != "None"],
                    "totalRevenue": float(row["total_revenue"] or 0),
                    "lastTransactionDate": row["last_transaction_date"].strftime("%Y-%m-%d")
                    if row["last_transaction_date"]
                    else None,
                }
                for row in rows
            ]
        )
    except Exception as exc:
        return jsonify({"error": f"Failed to load customers: {exc}"}), 500


@app.route("/api/customers/details", methods=["GET"])
def get_customer_details():
    try:
        customer_name = request.args.get("customerName", "").strip()
        if not customer_name:
            return jsonify({"error": "customerName is required"}), 400

        rows = fetch_transactions({"customer_name": customer_name})
        if not rows:
            return jsonify({"error": "Customer not found"}), 404

        frame = pd.DataFrame(rows)
        frame["Total Revenue"] = pd.to_numeric(frame["Total Revenue"], errors="coerce").fillna(0)
        frame["Units Sold"] = pd.to_numeric(frame["Units Sold"], errors="coerce").fillna(0)
        frame["Date"] = pd.to_datetime(frame["Date"], format="%d/%m/%Y", errors="coerce")
        frame = frame.dropna(subset=["Date"])

        payment_summary = (
            frame.groupby("Payment Method")["Total Revenue"].sum().reset_index().rename(
                columns={"Payment Method": "name", "Total Revenue": "value"}
            )
        )
        category_summary = (
            frame.groupby("Product Category")["Total Revenue"].sum().reset_index().rename(
                columns={"Product Category": "name", "Total Revenue": "value"}
            )
        )
        product_summary = (
            frame.groupby("Product Name")["Units Sold"].sum().reset_index().rename(
                columns={"Product Name": "name", "Units Sold": "value"}
            ).sort_values("value", ascending=False)
        )
        timeline = frame.groupby("Date")["Total Revenue"].sum().reset_index().sort_values("Date")
        timeline["Date"] = timeline["Date"].dt.strftime("%Y-%m-%d")

        profile = {
            "customerName": customer_name,
            "transactionCount": int(len(frame)),
            "uniquePhones": sorted(
                {str(phone) for phone in frame["Customer Phone"].dropna().tolist() if str(phone).strip()}
            ),
            "uniqueEmails": sorted(
                {str(email) for email in frame["Customer Email"].dropna().tolist() if str(email).strip()}
            ),
            "totalRevenue": round(float(frame["Total Revenue"].sum()), 2),
            "totalUnits": int(frame["Units Sold"].sum()),
            "firstVisit": frame["Date"].min().strftime("%Y-%m-%d") if not frame.empty else None,
            "lastVisit": frame["Date"].max().strftime("%Y-%m-%d") if not frame.empty else None,
        }

        return jsonify(
            {
                "profile": profile,
                "transactions": rows,
                "timeline": timeline.to_dict("records"),
                "paymentSummary": payment_summary.to_dict("records"),
                "categorySummary": category_summary.to_dict("records"),
                "productSummary": product_summary.to_dict("records"),
            }
        )
    except Exception as exc:
        return jsonify({"error": f"Failed to load customer details: {exc}"}), 500


@app.route("/api/chart_data", methods=["GET"])
def get_chart_data():
    try:
        rows = fetch_transactions()
        if not rows:
            return jsonify(
                {
                    "categories": [],
                    "products": [],
                    "category_sales_over_time": {},
                    "product_distribution_by_category": {},
                    "product_sales_history": {},
                    "transactions": [],
                }
            )

        sales_df = pd.DataFrame(rows)
        sales_df["Date"] = pd.to_datetime(sales_df["Date"], format="%d/%m/%Y")
        sales_df["Total Revenue"] = pd.to_numeric(sales_df["Total Revenue"], errors="coerce").fillna(0)
        sales_df["Units Sold"] = pd.to_numeric(sales_df["Units Sold"], errors="coerce").fillna(0)
        sales_df["DayOfWeek"] = sales_df["Date"].dt.day_name()
        sales_df["Month"] = sales_df["Date"].dt.to_period("M").astype(str)
        sales_df["Year"] = sales_df["Date"].dt.year.astype(str)
        sales_df["Day"] = sales_df["Date"].dt.strftime("%Y-%m-%d")

        categories = sorted(sales_df["Product Category"].dropna().unique().tolist())
        products = fetch_products()

        category_sales_over_time = (
            sales_df.groupby(["Date", "Product Category"])["Total Revenue"].sum().reset_index()
        )
        category_sales_pivot = (
            category_sales_over_time.pivot_table(
                index="Date",
                columns="Product Category",
                values="Total Revenue",
                aggfunc="sum",
            )
            .fillna(0)
            .reset_index()
        )
        category_sales_data = {
            category: category_sales_pivot[["Date", category]]
            .rename(columns={"Date": "Date", category: "TotalRevenue"})
            .assign(Date=lambda frame: frame["Date"].dt.strftime("%Y-%m-%d"))
            .to_dict("records")
            for category in categories
            if category in category_sales_pivot.columns
        }

        product_dist_by_cat = (
            sales_df.groupby(["Product Category", "Product Name"])["Units Sold"].sum().reset_index()
        ).rename(columns={"Units Sold": "UnitsSold", "Product Category": "ProductCategory", "Product Name": "ProductName"})
        product_dist_data = {
            category: product_dist_by_cat[product_dist_by_cat["ProductCategory"] == category].to_dict("records")
            for category in categories
        }

        product_sales_history = (
            sales_df.groupby(["Product Name", "Date"])["Units Sold"].sum().reset_index()
            .rename(columns={"Units Sold": "UnitsSold", "Product Name": "ProductName"})
        )
        product_history_data = {
            name: product_sales_history[product_sales_history["ProductName"] == name][["Date", "UnitsSold"]]
            .assign(Date=lambda frame: frame["Date"].dt.strftime("%Y-%m-%d"))
            .to_dict("records")
            for name in sales_df["Product Name"].unique()
        }

        raw_transactions = sales_df[
            [
                "Transaction ID",
                "Day",
                "DayOfWeek",
                "Month",
                "Year",
                "Product Category",
                "Product Name",
                "Units Sold",
                "Unit Price",
                "Total Revenue",
                "Payment Method",
                "Customer Phone",
                "Customer Email",
                "Transaction Note",
            ]
        ].rename(columns={"Day": "Date"}).to_dict("records")

        return jsonify(
            {
                "categories": categories,
                "products": products,
                "category_sales_over_time": category_sales_data,
                "product_distribution_by_category": product_dist_data,
                "product_sales_history": product_history_data,
                "transactions": [{key: make_json_safe(value) for key, value in row.items()} for row in raw_transactions],
            }
        )
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


def build_forecast_frame():
    rows = fetch_transactions()
    if not rows:
        return pd.DataFrame()
    frame = pd.DataFrame(rows)
    frame["Date"] = pd.to_datetime(frame["Date"], format="%d/%m/%Y")
    frame["Total Revenue"] = pd.to_numeric(frame["Total Revenue"], errors="coerce").fillna(0)
    frame["Units Sold"] = pd.to_numeric(frame["Units Sold"], errors="coerce").fillna(0)
    frame["Unit Price"] = pd.to_numeric(frame["Unit Price"], errors="coerce").fillna(0)

    daily = (
        frame.groupby("Date", as_index=False)
        .agg(
            TotalRevenue=("Total Revenue", "sum"),
            TotalUnitsSold=("Units Sold", "sum"),
            AvgUnitPrice=("Unit Price", "mean"),
        )
        .sort_values("Date")
    )
    daily["day_index"] = np.arange(len(daily))
    daily["day_of_week"] = daily["Date"].dt.dayofweek
    return daily


def evaluate_regression_models(X_train, X_test, y_train, y_test):
    models = {
        "linear": LinearRegression(),
        "polynomial": make_pipeline(PolynomialFeatures(degree=2, include_bias=False), LinearRegression()),
        "decision_tree": DecisionTreeRegressor(random_state=42, max_depth=5),
        "random_forest": RandomForestRegressor(random_state=42, n_estimators=150),
    }
    results = {}
    for name, model in models.items():
        model.fit(X_train, y_train)
        predictions = model.predict(X_test)
        results[name] = {
            "model": model,
            "mae": mean_absolute_error(y_test, predictions),
        }
    return results


@app.route("/api/predict/forecast", methods=["GET"])
def get_sales_forecast():
    model_type = request.args.get("model", "best")
    frame = build_forecast_frame()
    if frame.empty or len(frame) < 8:
        return jsonify({"error": "Not enough data for forecast"}), 400

    try:
        features = ["day_index", "day_of_week", "TotalUnitsSold", "AvgUnitPrice"]
        X = frame[features].to_numpy()
        y = frame["TotalRevenue"].to_numpy()
        split_index = max(int(len(frame) * 0.8), len(frame) - 5)
        X_train, X_test = X[:split_index], X[split_index:]
        y_train, y_test = y[:split_index], y[split_index:]

        results = evaluate_regression_models(X_train, X_test, y_train, y_test)
        if model_type == "best":
            selected_name = min(results, key=lambda key: results[key]["mae"])
        elif model_type in results:
            selected_name = model_type
        else:
            selected_name = "random_forest"

        selected_model = results[selected_name]["model"]
        selected_mae = results[selected_name]["mae"]

        # Train on full dataset
        selected_model.fit(X, y)

        # Estimate expected daily units sold and average unit price for future projection
        avg_recent_units = frame["TotalUnitsSold"].tail(14).mean()
        avg_recent_price = frame["AvgUnitPrice"].tail(14).mean()

        future_days = 30
        last_date = frame["Date"].iloc[-1]
        future_dates = pd.to_datetime(last_date) + pd.to_timedelta(np.arange(1, future_days + 1), unit="d")

        future_features = []
        for i, f_date in enumerate(future_dates):
            next_day_index = len(frame) + i
            next_day_of_week = f_date.dayofweek
            future_features.append([next_day_index, next_day_of_week, avg_recent_units, avg_recent_price])

        future_X = np.array(future_features)
        forecast_values = selected_model.predict(future_X)

        forecast_data = [
            {"date": date.strftime("%Y-%m-%d"), "forecast": round(max(0, float(value)), 2)}
            for date, value in zip(future_dates, forecast_values)
        ]
        return jsonify(
            {
                "forecast": forecast_data,
                "mae": round(float(selected_mae), 2),
                "model_used": selected_name,
                "features_used": features,
            }
        )
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@app.route("/api/predict/product_classification", methods=["GET"])
def get_product_classification():
    model_type = request.args.get("model", "best")
    rows = fetch_transactions()
    if not rows:
        return jsonify({"error": "Dataset not found"}), 404

    try:
        frame = pd.DataFrame(rows)
        frame["Units Sold"] = pd.to_numeric(frame["Units Sold"], errors="coerce").fillna(0)
        frame["Unit Price"] = pd.to_numeric(frame["Unit Price"], errors="coerce").fillna(0)
        product_sales = (
            frame.groupby("Product Name")
            .agg(
                TotalUnitsSold=("Units Sold", "sum"),
                AveragePrice=("Unit Price", "mean"),
                Category=("Product Category", "first"),
            )
            .reset_index()
        )
        product_sales["SalesRank"] = product_sales["TotalUnitsSold"].rank(method="first")
        try:
            product_sales["Performance"] = pd.qcut(
                product_sales["SalesRank"],
                q=3,
                labels=["Slow-Moving", "Average Seller", "Best Seller"],
                duplicates="drop",
            )
        except Exception:
            ranks = product_sales["SalesRank"].rank(pct=True)
            product_sales["Performance"] = pd.cut(
                ranks,
                bins=[0, 0.33, 0.66, 1.0],
                labels=["Slow-Moving", "Average Seller", "Best Seller"],
                include_lowest=True,
            )
        X = product_sales[["Category", "AveragePrice"]]
        y = product_sales["Performance"]
        preprocessor = make_column_transformer(
            (OneHotEncoder(handle_unknown="ignore"), ["Category"]),
            remainder=make_pipeline(SimpleImputer(strategy="median")),
        )
        X_train, X_test, y_train, y_test = train_test_split(
            X,
            y,
            test_size=0.25,
            random_state=42,
            stratify=y if y.nunique() > 1 and y.value_counts().min() > 1 else None,
        )
        models = {
            "Decision Tree": make_pipeline(preprocessor, DecisionTreeClassifier(random_state=42)),
            "Logistic Regression": make_pipeline(
                preprocessor, LogisticRegression(random_state=42, max_iter=1000)
            ),
            "Random Forest": make_pipeline(
                preprocessor, RandomForestClassifier(random_state=42, n_estimators=200)
            ),
        }
        results = {}
        for name, model in models.items():
            model.fit(X_train, y_train)
            accuracy = accuracy_score(y_test, model.predict(X_test))
            results[name] = {"model": model, "accuracy": accuracy}

        if model_type == "decision_tree":
            final_model_name = "Decision Tree"
        elif model_type == "logistic_regression":
            final_model_name = "Logistic Regression"
        elif model_type == "random_forest":
            final_model_name = "Random Forest"
        else:
            final_model_name = max(results, key=lambda key: results[key]["accuracy"])

        selected_model = results[final_model_name]["model"]
        selected_accuracy = results[final_model_name]["accuracy"]
        product_sales["PredictedPerformance"] = selected_model.predict(X)
        model_used_name = f"Best ({final_model_name})" if model_type == "best" else final_model_name
        return jsonify(
            {
                "model_accuracy": round(float(selected_accuracy), 2),
                "model_used": model_used_name,
                "classified_products": product_sales.to_dict(orient="records"),
            }
        )
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@app.route("/api/predict/product_clustering", methods=["GET"])
@app.route("/api/predict/customer_clustering", methods=["GET"])
def get_customer_clustering():
    rows = fetch_transactions()
    if not rows:
        return jsonify({"error": "Dataset not found"}), 404

    try:
        frame = pd.DataFrame(rows)
        frame["Units Sold"] = pd.to_numeric(frame["Units Sold"], errors="coerce").fillna(0)
        frame["Unit Price"] = pd.to_numeric(frame["Unit Price"], errors="coerce").fillna(0)
        frame["Total Revenue"] = pd.to_numeric(frame["Total Revenue"], errors="coerce").fillna(0)

        # Filter for rows that have customer name information
        customer_frame = frame[frame["Customer Name"].notna() & (frame["Customer Name"].astype(str).str.strip() != "") & (frame["Customer Name"].astype(str).str.strip() != "None")]
        
        # If no customer data exists, fallback to grouping by payment/category proxy to prevent crash
        if customer_frame.empty:
            customer_frame = frame.copy()
            customer_frame["Customer Name"] = customer_frame["Product Name"]

        # Aggregate RFM metrics per customer
        customer_data = (
            customer_frame.groupby("Customer Name")
            .agg(
                TotalRevenue=("Total Revenue", "sum"),
                TransactionCount=("Units Sold", "count"),
                TotalUnitsSold=("Units Sold", "sum"),
                AvgOrderValue=("Total Revenue", "mean"),
            )
            .reset_index()
        )

        n_clusters = min(3, len(customer_data))
        if n_clusters < 1:
            return jsonify({"error": "Not enough customer data to form clusters."}), 400

        features = ["TotalRevenue", "TransactionCount", "AvgOrderValue"]
        X = customer_data[features]
        scaler = StandardScaler()
        X_scaled = scaler.fit_transform(X)

        kmeans = KMeans(n_clusters=n_clusters, n_init=10, random_state=42)
        customer_data["Cluster"] = kmeans.fit_predict(X_scaled)

        # Sort clusters by mean TotalRevenue to map standard human labels
        cluster_order = customer_data.groupby("Cluster")["TotalRevenue"].mean().sort_values().index.tolist()
        label_map = {}
        if len(cluster_order) == 3:
            label_map[cluster_order[0]] = "Occasional / Low-Value Customer"
            label_map[cluster_order[1]] = "Regular / Mid-Tier Customer"
            label_map[cluster_order[2]] = "High-Value / VIP Customer"
        else:
            for idx, c_id in enumerate(cluster_order):
                label_map[c_id] = f"Segment {idx + 1}"

        customer_data["Segment"] = customer_data["Cluster"].map(label_map)

        return jsonify(
            {
                "clustered_customers": customer_data.to_dict(orient="records"),
                "clustered_products": customer_data.to_dict(orient="records"),  # backward compat
                "optimal_k": n_clusters,
                "features_used": features,
            }
        )
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@app.route("/api/assistant/query", methods=["GET", "POST"])
@app.route("/api/rag/query", methods=["GET", "POST"])
def assistant_query():
    try:
        if request.method == "POST":
            payload = request.get_json(force=True)
            query_text = (payload.get("query") or "").strip()
        else:
            query_text = (request.args.get("query") or request.args.get("q") or "").strip()

        if not query_text:
            return jsonify({"error": "query is required"}), 400
        result = answer_question(query_text)
        result["query"] = query_text
        return jsonify(result)
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@app.route("/api/assistant/reindex", methods=["POST"])
@app.route("/api/rag/reindex", methods=["POST"])
def assistant_reindex():
    try:
        ensure_assistant_index()
        return jsonify({"message": "Assistant refreshed successfully."})
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


if __name__ == "__main__":
    initialize_app_data()
    app.run(debug=True, host="0.0.0.0", port=APP_PORT)
