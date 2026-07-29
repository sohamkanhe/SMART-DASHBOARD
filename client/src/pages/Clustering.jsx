import React, { useState, useEffect } from 'react';
import api from '../api';
import { ScatterChart, Scatter, XAxis, YAxis, ZAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer } from 'recharts';
import './Clustering.css';

const Clustering = () => {
  const [customers, setCustomers] = useState([]);
  const [optimalK, setOptimalK] = useState(3);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  useEffect(() => {
    const fetchClusteringData = async () => {
      try {
        const response = await api.get('/predict/customer_clustering');
        setCustomers(response.data.clustered_customers || response.data.clustered_products || []);
        setOptimalK(response.data.optimal_k || 3);
      } catch (err) {
        const errorMessage = err.response?.data?.error || 'Failed to fetch clustering data.';
        setError(errorMessage);
      } finally {
        setLoading(false);
      }
    };
    fetchClusteringData();
  }, []);
  
  const CustomTooltip = ({ active, payload }) => {
    if (active && payload && payload.length) {
      const data = payload[0].payload;
      return (
        <div className="custom-tooltip">
          <p className="label"><strong>{data['Customer Name']}</strong></p>
          <p>Total Revenue: ${Number(data.TotalRevenue || 0).toFixed(2)}</p>
          <p>Orders Count: {data.TransactionCount}</p>
          <p>Avg Order Value: ${Number(data.AvgOrderValue || 0).toFixed(2)}</p>
          <p>Segment: <em>{data.Segment || `Cluster ${data.Cluster}`}</em></p>
        </div>
      );
    }
    return null;
  };

  if (loading) return <div className="clustering-container"><p>Running Customer K-Means Clustering...</p></div>;
  if (error) return <div className="clustering-container error-message">{error}</div>;

  // Group data by segment for scatter plot colors
  const segments = Array.from(new Set(customers.map(c => c.Segment || `Cluster ${c.Cluster}`)));
  const colors = ['#ef4444', '#f59e0b', '#10b981', '#6366f1', '#ec4899'];

  return (
    <div className="clustering-container">
      <div className="clustering-header">
        <h2>Customer Segmentation (K-Means Clustering)</h2>
        <p>Customers are segmented into {optimalK} clusters based on <strong>Total Revenue (Monetary)</strong>, <strong>Transaction Count (Frequency)</strong>, and <strong>Average Order Value</strong>.</p>
      </div>

      <div className="chart-container">
        <h3>Customer Value Segments</h3>
        <ResponsiveContainer width="100%" height={500}>
          <ScatterChart margin={{ top: 20, right: 30, bottom: 20, left: 30 }}>
            <CartesianGrid stroke="#333" />
            <XAxis type="number" dataKey="TotalRevenue" name="Total Revenue" unit="$" stroke="#888" />
            <YAxis type="number" dataKey="TransactionCount" name="Transaction Count" stroke="#888" />
            <ZAxis type="category" dataKey="Customer Name" name="Customer Name" />
            <Tooltip content={<CustomTooltip />} cursor={{ strokeDasharray: '3 3' }} />
            <Legend />
            {segments.map((segmentName, index) => (
              <Scatter
                key={segmentName}
                name={segmentName}
                data={customers.filter(c => (c.Segment || `Cluster ${c.Cluster}`) === segmentName)}
                fill={colors[index % colors.length]}
              />
            ))}
          </ScatterChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
};

export default Clustering;
