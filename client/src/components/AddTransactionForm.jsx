import React, { useState, useEffect } from 'react';
import api from '../api';
import './AddTransactionForm.css';

const AddTransactionForm = ({ onAdd }) => {
  const [products, setProducts] = useState([]);
  const [categories, setCategories] = useState([]);
  const [selectedCategory, setSelectedCategory] = useState('');
  const [selectedProduct, setSelectedProduct] = useState('');
  const [unitPrice, setUnitPrice] = useState('');
  const [unitsSold, setUnitsSold] = useState(1);
  const [paymentMethod, setPaymentMethod] = useState('Credit Card');
  const [customerPhone, setCustomerPhone] = useState('');
  const [customerEmail, setCustomerEmail] = useState('');
  const [transactionNote, setTransactionNote] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  // Fetch products on mount
  useEffect(() => {
    const fetchProducts = async () => {
      try {
        const response = await api.get('/products');
        const productList = response.data;
        setProducts(productList);
        
        // Extract unique categories
        const uniqueCategories = [...new Set(productList.map(p => p.ProductCategory))];
        setCategories(uniqueCategories);
        
        if (uniqueCategories.length > 0) {
          setSelectedCategory(uniqueCategories[0]);
          const firstCategoryProducts = productList.filter(p => p.ProductCategory === uniqueCategories[0]);
          if (firstCategoryProducts.length > 0) {
            setSelectedProduct(firstCategoryProducts[0].ProductName);
            setUnitPrice(firstCategoryProducts[0].UnitPrice);
          }
        }
        setLoading(false);
      } catch (err) {
        setError('Failed to load products');
        console.error(err);
        setLoading(false);
      }
    };
    
    fetchProducts();
  }, []);

  // Filter products by selected category
  const filteredProducts = products.filter(p => p.ProductCategory === selectedCategory);

  // Update unit price when product is selected
  useEffect(() => {
    const product = products.find(p => p.ProductName === selectedProduct);
    if (product) {
      setUnitPrice(product.UnitPrice);
    }
  }, [selectedProduct, products]);

  const handleSubmit = (e) => {
    e.preventDefault();
    
    if (!selectedCategory || !selectedProduct || !unitPrice) {
      alert('Please fill in all required fields.');
      return;
    }

    const transactionData = {
      ProductCategory: selectedCategory,
      ProductName: selectedProduct,
      UnitPrice: parseFloat(unitPrice),
      UnitsSold: parseInt(unitsSold, 10),
      PaymentMethod: paymentMethod,
      CustomerPhone: customerPhone.trim() || undefined,
      CustomerEmail: customerEmail.trim() || undefined,
      TransactionNote: transactionNote.trim() || undefined,
    };

    onAdd(transactionData);
    
    // Reset form
    if (filteredProducts.length > 0) {
      setSelectedProduct(filteredProducts[0].ProductName);
      setUnitPrice(filteredProducts[0].UnitPrice);
    }
    setUnitsSold(1);
    setCustomerPhone('');
    setCustomerEmail('');
    setTransactionNote('');
  };

  if (loading) {
    return <div className="add-transaction-form"><p>Loading products...</p></div>;
  }

  return (
    <form className="add-transaction-form" onSubmit={handleSubmit}>
      <h3>Add New Transaction</h3>
      {error && <p style={{ color: 'red' }}>{error}</p>}
      <div className="form-inputs">
        <select 
          value={selectedCategory} 
          onChange={(e) => {
            setSelectedCategory(e.target.value);
            const productsInCategory = products.filter(p => p.ProductCategory === e.target.value);
            if (productsInCategory.length > 0) {
              setSelectedProduct(productsInCategory[0].ProductName);
              setUnitPrice(productsInCategory[0].UnitPrice);
            }
          }}
        >
          <option value="">Select Category</option>
          {categories.map(cat => (
            <option key={cat} value={cat}>{cat}</option>
          ))}
        </select>

        <select 
          value={selectedProduct} 
          onChange={(e) => setSelectedProduct(e.target.value)}
        >
          <option value="">Select Product</option>
          {filteredProducts.map(product => (
            <option key={product.ProductName} value={product.ProductName}>
              {product.ProductName} (${product.UnitPrice})
            </option>
          ))}
        </select>

        <input
          type="number"
          placeholder="Unit Price"
          value={unitPrice}
          onChange={(e) => setUnitPrice(e.target.value)}
          step="0.01"
          readOnly
        />

        <input
          type="number"
          min="1"
          placeholder="Units Sold"
          value={unitsSold}
          onChange={(e) => setUnitsSold(e.target.value)}
        />

        <select value={paymentMethod} onChange={(e) => setPaymentMethod(e.target.value)}>
          <option value="Credit Card">Credit Card</option>
          <option value="Debit Card">Debit Card</option>
          <option value="PayPal">PayPal</option>
          <option value="Bank Transfer">Bank Transfer</option>
          <option value="Cash">Cash</option>
        </select>

        <input
          type="text"
          placeholder="Customer phone (optional)"
          value={customerPhone}
          onChange={(e) => setCustomerPhone(e.target.value)}
        />

        <input
          type="email"
          placeholder="Customer email (optional)"
          value={customerEmail}
          onChange={(e) => setCustomerEmail(e.target.value)}
        />

        <input
          type="text"
          placeholder="Transaction note (optional)"
          value={transactionNote}
          onChange={(e) => setTransactionNote(e.target.value)}
        />

        <button type="submit">Add Transaction</button>
      </div>
    </form>
  );
};

export default AddTransactionForm;
