import React, { useState, useEffect } from 'react';
import api from '../api';
import { BarChart, Bar, PieChart, Pie, Cell, LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer } from 'recharts';
import './Charts.css';

const WEEKDAY_ORDER = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];

const groupTimeSeries = (transactions, granularity, selectedCategory, selectedProduct) => {
  const filtered = transactions.filter((row) => {
    if (selectedProduct) {
      return row['Product Name'] === selectedProduct;
    }
    if (selectedCategory) {
      return row['Product Category'] === selectedCategory;
    }
    return true;
  });

  const buckets = new Map();

  filtered.forEach((row) => {
    const revenue = Number(row['Total Revenue'] || 0);
    const units = Number(row['Units Sold'] || 0);
    const date = new Date(row.Date);
    if (Number.isNaN(date.getTime())) return;

    let key;
    let sortValue;
    if (granularity === 'weekday') {
      key = row.DayOfWeek || WEEKDAY_ORDER[date.getDay()];
      sortValue = WEEKDAY_ORDER.indexOf(key);
    } else if (granularity === 'month') {
      key = row.Month || `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}`;
      sortValue = key;
    } else if (granularity === 'year') {
      key = row.Year || String(date.getFullYear());
      sortValue = Number(key);
    } else {
      key = row.Date;
      sortValue = date.getTime();
    }

    if (!buckets.has(key)) {
      buckets.set(key, { label: key, sortValue, TotalRevenue: 0, UnitsSold: 0 });
    }

    const bucket = buckets.get(key);
    bucket.TotalRevenue += revenue;
    bucket.UnitsSold += units;
  });

  return Array.from(buckets.values())
    .sort((a, b) => {
      if (typeof a.sortValue === 'number' && typeof b.sortValue === 'number') {
        return a.sortValue - b.sortValue;
      }
      return String(a.sortValue).localeCompare(String(b.sortValue));
    })
    .map(({ label, TotalRevenue, UnitsSold }) => ({
      label,
      TotalRevenue: Number(TotalRevenue.toFixed(2)),
      UnitsSold,
    }));
};

const Charts = () => {
  const [chartData, setChartData] = useState(null);
  const [categories, setCategories] = useState([]);
  const [products, setProducts] = useState([]);
  const [selectedCategory, setSelectedCategory] = useState('');
  const [selectedProduct, setSelectedProduct] = useState('');
  const [timeGranularity, setTimeGranularity] = useState('day');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  // Fetch initial data (categories and products)
  useEffect(() => {
    const fetchInitialData = async () => {
      try {
        const response = await api.get('/chart_data');
        setCategories(response.data.categories);
        setProducts(response.data.products);
        setChartData(response.data);
        // Set a default category to show a chart on first load
        if (response.data.categories.length > 0) {
          setSelectedCategory(response.data.categories[0]);
        }
      } catch (err) {
        setError('Failed to fetch chart data.');
      } finally {
        setLoading(false);
      }
    };
    fetchInitialData();
  }, []);

  const handleCategoryChange = (e) => {
    setSelectedCategory(e.target.value);
    setSelectedProduct(''); // Reset product selection when category changes
  };

  const handleProductChange = (e) => {
    setSelectedProduct(e.target.value);
  };

  const renderChart = () => {
    if (!chartData) return null;
    const timeSeries = groupTimeSeries(
      chartData.transactions || [],
      timeGranularity,
      selectedCategory,
      selectedProduct,
    );

    const timeChartTitle = {
      day: 'Daily Revenue Trend',
      weekday: 'Revenue by Day of Week',
      month: 'Revenue by Month',
      year: 'Revenue by Year',
    }[timeGranularity];

    const timeChartSubtitle = selectedProduct
      ? `Filtered to ${selectedProduct}`
      : selectedCategory
        ? `Filtered to ${selectedCategory}`
        : 'All transactions';

    const renderTimeSummary = () => (
      <div className="chart-wrapper">
        <h3>{timeChartTitle}</h3>
        <p className="chart-subtitle">{timeChartSubtitle}</p>
        {timeSeries.length === 0 ? (
          <p className="empty-chart-message">No sales data available for this filter.</p>
        ) : (
          <ResponsiveContainer width="100%" height={320}>
            <LineChart data={timeSeries}>
              <CartesianGrid strokeDasharray="3 3" stroke="#333" />
              <XAxis dataKey="label" />
              <YAxis />
              <Tooltip />
              <Legend />
              <Line type="monotone" dataKey="TotalRevenue" stroke="#82ca9d" name="Total Revenue" />
            </LineChart>
          </ResponsiveContainer>
        )}
      </div>
    );

    // SCENARIO 3: A specific product is selected
    if (selectedProduct) {
      const productHistory = chartData.product_sales_history[selectedProduct] || [];
      return (
        <div className="chart-stack">
          {renderTimeSummary()}
          <div className="chart-wrapper">
            <h3>Sales History for: {selectedProduct}</h3>
            <ResponsiveContainer width="100%" height={400}>
              <BarChart data={productHistory}>
                <CartesianGrid strokeDasharray="3 3" stroke="#333" />
                <XAxis dataKey="Date" />
                <YAxis allowDecimals={false} />
                <Tooltip />
                <Legend />
                <Bar dataKey="UnitsSold" fill="#8884d8" name="Units Sold" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      );
    }

    // SCENARIO 2: A category is selected (but no product)
    if (selectedCategory) {
      const categorySales = chartData.category_sales_over_time[selectedCategory] || [];
      const productDistribution = chartData.product_distribution_by_category[selectedCategory] || [];
      const COLORS = ['#0088FE', '#00C49F', '#FFBB28', '#FF8042', '#AF19FF'];

      return (
        <div className="chart-stack">
          {renderTimeSummary()}
          <div className="chart-grid">
            <div className="chart-wrapper">
              <h3>Sales Over Time for: {selectedCategory}</h3>
              <ResponsiveContainer width="100%" height={300}>
                <LineChart data={categorySales}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#333" />
                  <XAxis dataKey="Date" />
                  <YAxis />
                  <Tooltip />
                  <Legend />
                  <Line type="monotone" dataKey="TotalRevenue" stroke="#82ca9d" name="Total Revenue" />
                </LineChart>
              </ResponsiveContainer>
            </div>
            <div className="chart-wrapper">
              <h3>Product Distribution in: {selectedCategory}</h3>
              <ResponsiveContainer width="100%" height={300}>
                <PieChart>
                  <Pie data={productDistribution} dataKey="UnitsSold" nameKey="ProductName" cx="50%" cy="50%" outerRadius={100} label>
                    {productDistribution.map((entry, index) => (
                      <Cell key={`cell-${index}`} fill={COLORS[index % COLORS.length]} />
                    ))}
                  </Pie>
                  <Tooltip />
                </PieChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>
      );
    }
    
    // SCENARIO 1: Nothing is selected (initial state)
    return (
      <div className="chart-stack">
        {renderTimeSummary()}
        <p>Please select a category to view the category charts.</p>
      </div>
    );
  };

  if (loading) return <div className="charts-container"><p>Loading chart data...</p></div>;
  if (error) return <div className="charts-container error-message">{error}</div>;

  return (
    <div className="charts-container">
      <div className="charts-header">
        <h2>Chart Analysis</h2>
        <p>Filter by category or product to visualize sales data.</p>
      </div>
      <div className="filter-controls">
        <select onChange={handleCategoryChange} value={selectedCategory}>
          <option value="">-- Select a Category --</option>
          {categories.map(cat => <option key={cat} value={cat}>{cat}</option>)}
        </select>
        
        {selectedCategory && (
          <select onChange={handleProductChange} value={selectedProduct}>
            <option value="">-- Select a Product (Optional) --</option>
            {products
              .filter(p => p.ProductCategory === selectedCategory)
              .map(p => <option key={p.ProductName} value={p.ProductName}>{p.ProductName}</option>)}
          </select>
        )}

        <select onChange={(e) => setTimeGranularity(e.target.value)} value={timeGranularity}>
          <option value="day">Group by Day</option>
          <option value="weekday">Group by Day of Week</option>
          <option value="month">Group by Month</option>
          <option value="year">Group by Year</option>
        </select>
      </div>
      <div className="chart-display-area">
        {renderChart()}
      </div>
    </div>
  );
};

export default Charts;
