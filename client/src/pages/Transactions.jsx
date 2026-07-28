import React, { useState, useEffect, useCallback } from 'react';
import api from '../api';
import TransactionsTable from '../components/TransactionsTable';
import AddTransactionForm from '../components/AddTransactionForm';
import './Transactions.css';

const Transactions = () => {
  const [transactions, setTransactions] = useState([]);
  const [error, setError] = useState(null);
  const [filters, setFilters] = useState({
    customerPhone: '',
    customerEmail: '',
  });
  const [appliedFilters, setAppliedFilters] = useState({
    customerPhone: '',
    customerEmail: '',
  });

  const fetchTransactions = useCallback(async () => {
    try {
      const response = await api.get('/transactions', { params: appliedFilters });
      setTransactions(response.data);
    } catch (err) {
      setError('Failed to fetch transactions. Is the backend server running?');
      console.error(err);
    }
  }, [appliedFilters]);

  useEffect(() => {
    fetchTransactions();
  }, [fetchTransactions]);

  const handleFilterChange = (field, value) => {
    setFilters((current) => ({ ...current, [field]: value }));
  };

  const applyFilters = () => {
    setAppliedFilters(filters);
  };

  const handleDownloadCsv = async () => {
    try {
      const response = await api.get('/transactions/export', {
        params: appliedFilters,
        responseType: 'blob',
      });
      const url = window.URL.createObjectURL(new Blob([response.data], { type: 'text/csv' }));
      const link = document.createElement('a');
      link.href = url;
      link.setAttribute('download', 'transactions.csv');
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.URL.revokeObjectURL(url);
    } catch (err) {
      setError('Failed to download CSV export.');
      console.error(err);
    }
  };

  const handleAddTransaction = async (transactionData) => {
    try {
      await api.post('/transactions', transactionData);
      fetchTransactions(); // Refresh
    } catch (err) {
      setError('Failed to add transaction.');
      console.error(err);
    }
  };

  const handleDeleteTransaction = async (id) => {
    try {
      await api.delete(`/transactions/${id}`);
      fetchTransactions(); // Refresh
    } catch (err) {
      setError('Failed to delete transaction.');
      console.error(err);
    }
  };
  
  const handleUpdateTransaction = async (id, updatedData) => {
    try {
        await api.put(`/transactions/${id}`, updatedData);
        fetchTransactions(); // Refresh
    } catch (err) {
        setError('Failed to update transaction.');
        console.error(err);
    }
  };

  return (
    <div className="transactions-page-container">
      <h2>Manage Transactions</h2>
      {error && <p className="error-message">{error}</p>}
      <div className="transactions-toolbar">
        <div className="filter-group">
          <input
            type="text"
            placeholder="Filter by customer phone"
            value={filters.customerPhone}
            onChange={(e) => handleFilterChange('customerPhone', e.target.value)}
          />
          <input
            type="email"
            placeholder="Filter by customer email"
            value={filters.customerEmail}
            onChange={(e) => handleFilterChange('customerEmail', e.target.value)}
          />
          <button type="button" onClick={applyFilters}>Apply Filters</button>
          <button
            type="button"
            className="secondary"
            onClick={() => {
              const cleared = { customerPhone: '', customerEmail: '' };
              setFilters(cleared);
              setAppliedFilters(cleared);
            }}
          >
            Reset
          </button>
        </div>
        <button type="button" className="download-button" onClick={handleDownloadCsv}>
          Download CSV
        </button>
      </div>
      <AddTransactionForm onAdd={handleAddTransaction} />
      <TransactionsTable 
        transactions={transactions} 
        onDelete={handleDeleteTransaction}
        onUpdate={handleUpdateTransaction}
      />
    </div>
  );
};

export default Transactions;
