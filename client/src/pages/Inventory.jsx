import React, { useEffect, useMemo, useState } from 'react';
import api from '../api';
import './Inventory.css';

const emptyForm = {
  ProductName: '',
  ProductCategory: '',
  UnitPrice: '',
  StockQuantity: 0,
};

const Inventory = () => {
  const [products, setProducts] = useState([]);
  const [form, setForm] = useState(emptyForm);
  const [editingId, setEditingId] = useState(null);
  const [search, setSearch] = useState('');
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(true);

  const fetchProducts = async (searchValue = '') => {
    try {
      setLoading(true);
      const response = await api.get('/inventory/products', {
        params: searchValue ? { q: searchValue } : {},
      });
      setProducts(response.data);
    } catch (err) {
      setError(err.response?.data?.error || 'Failed to load inventory.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchProducts();
  }, []);

  const filteredProducts = useMemo(() => products, [products]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    try {
      setError(null);
      if (editingId) {
        await api.put(`/inventory/products/${editingId}`, form);
      } else {
        await api.post('/inventory/products', form);
      }
      setForm(emptyForm);
      setEditingId(null);
      await fetchProducts(search);
    } catch (err) {
      setError(err.response?.data?.error || 'Failed to save product.');
    }
  };

  const handleEdit = (product) => {
    setEditingId(product['Product ID']);
    setForm({
      ProductName: product.ProductName,
      ProductCategory: product.ProductCategory,
      UnitPrice: product.UnitPrice,
      StockQuantity: product.StockQuantity ?? 0,
    });
  };

  const handleDelete = async (id) => {
    if (!window.confirm('Delete this product from inventory?')) return;
    try {
      await api.delete(`/inventory/products/${id}`);
      await fetchProducts(search);
    } catch (err) {
      setError(err.response?.data?.error || 'Failed to delete product.');
    }
  };

  const applySearch = async () => {
    await fetchProducts(search);
  };

  const resetForm = () => {
    setForm(emptyForm);
    setEditingId(null);
  };

  return (
    <div className="inventory-page">
      <div className="inventory-header">
        <div>
          <h2>Inventory Management</h2>
          <p>Add, edit, search, and remove products stored in MySQL.</p>
        </div>
        <div className="inventory-search">
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search products or categories"
          />
          <button type="button" onClick={applySearch}>Search</button>
          <button type="button" className="secondary" onClick={() => { setSearch(''); fetchProducts(''); }}>
            Reset
          </button>
        </div>
      </div>

      {error && <p className="inventory-error">{error}</p>}

      <section className="inventory-form-card">
        <h3>{editingId ? 'Edit Product' : 'Add Product'}</h3>
        <form className="inventory-form" onSubmit={handleSubmit}>
          <input
            type="text"
            placeholder="Product name"
            value={form.ProductName}
            onChange={(e) => setForm((current) => ({ ...current, ProductName: e.target.value }))}
            required
          />
          <input
            type="text"
            placeholder="Category"
            value={form.ProductCategory}
            onChange={(e) => setForm((current) => ({ ...current, ProductCategory: e.target.value }))}
            required
          />
          <input
            type="number"
            step="0.01"
            placeholder="Price"
            value={form.UnitPrice}
            onChange={(e) => setForm((current) => ({ ...current, UnitPrice: e.target.value }))}
            required
          />
          <input
            type="number"
            min="0"
            placeholder="Stock quantity"
            value={form.StockQuantity}
            onChange={(e) => setForm((current) => ({ ...current, StockQuantity: e.target.value }))}
          />
          <div className="inventory-form-actions">
            <button type="submit">{editingId ? 'Update Product' : 'Add Product'}</button>
            <button type="button" className="secondary" onClick={resetForm}>Clear</button>
          </div>
        </form>
      </section>

      <section className="inventory-table-card">
        <div className="inventory-table-header">
          <h3>Current Stock</h3>
          <span>{filteredProducts.length} products</span>
        </div>
        {loading ? (
          <p className="inventory-loading">Loading inventory...</p>
        ) : (
          <div className="inventory-table-wrap">
            <table className="inventory-table">
              <thead>
                <tr>
                  <th>Product</th>
                  <th>Category</th>
                  <th>Price</th>
                  <th>Stock</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {filteredProducts.map((product) => (
                  <tr key={product['Product ID']}>
                    <td>{product.ProductName}</td>
                    <td>{product.ProductCategory}</td>
                    <td>${Number(product.UnitPrice).toFixed(2)}</td>
                    <td>{product.StockQuantity}</td>
                    <td className="inventory-actions">
                      <button type="button" onClick={() => handleEdit(product)}>Edit</button>
                      <button type="button" className="danger" onClick={() => handleDelete(product['Product ID'])}>
                        Delete
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
};

export default Inventory;
