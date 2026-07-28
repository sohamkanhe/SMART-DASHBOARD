import React, { useState } from 'react';
import './TransactionsTable.css';
import { FiTrash2, FiEdit, FiSave, FiXCircle } from 'react-icons/fi';

const TransactionsTable = ({ transactions, onDelete, onUpdate }) => {
  const [editRowId, setEditRowId] = useState(null);
  const [editedData, setEditedData] = useState({});

  const handleEditClick = (transaction) => {
    setEditRowId(transaction['Transaction ID']);
    setEditedData(transaction);
  };

  const handleCancelClick = () => {
    setEditRowId(null);
    setEditedData({});
  };

  const handleSaveClick = (id) => {
    if (onUpdate) {
      onUpdate(id, editedData);
    }
    setEditRowId(null);
  };

  const handleInputChange = (e, field) => {
    setEditedData({ ...editedData, [field]: e.target.value });
  };
  
  return (
    <div className="transactions-table-container">
      <h3>Recent Transactions</h3>
      <table className="transactions-table">
        <thead>
          <tr>
            <th>Date</th>
            <th>Product</th>
            <th>Category</th>
            <th>Qty</th>
            <th>Unit Price</th>
            <th>Total Revenue</th>
            <th>Payment Method</th>
            <th>Customer</th>
            {(onDelete || onUpdate) && <th>Actions</th>}
          </tr>
        </thead>
        <tbody>
          {transactions.map((item) => (
            <tr key={item['Transaction ID']}>
              {editRowId === item['Transaction ID'] ? (
                <>
                  <td><input type="text" value={editedData.Date || ''} onChange={(e) => handleInputChange(e, 'Date')} /></td>
                  <td><input type="text" value={editedData['Product Name'] || ''} onChange={(e) => handleInputChange(e, 'Product Name')} /></td>
                  <td><input type="text" value={editedData['Product Category'] || ''} onChange={(e) => handleInputChange(e, 'Product Category')} /></td>
                  <td><input type="number" min="1" value={editedData['Units Sold'] || ''} onChange={(e) => handleInputChange(e, 'Units Sold')} /></td>
                  <td><input type="number" value={editedData['Unit Price'] || ''} step="0.01" onChange={(e) => handleInputChange(e, 'Unit Price')} /></td>
                  <td><input type="number" value={editedData['Total Revenue'] || ''} step="0.01" onChange={(e) => handleInputChange(e, 'Total Revenue')} /></td>
                  <td><input type="text" value={editedData['Payment Method'] || ''} onChange={(e) => handleInputChange(e, 'Payment Method')} /></td>
                  <td>
                    <input type="text" value={editedData['Customer Phone'] || ''} onChange={(e) => handleInputChange(e, 'Customer Phone')} placeholder="Phone" />
                    <input type="email" value={editedData['Customer Email'] || ''} onChange={(e) => handleInputChange(e, 'Customer Email')} placeholder="Email" />
                  </td>
                  {(onDelete || onUpdate) && (
                    <td className="actions-cell">
                      {onUpdate && <button className="action-button save" onClick={() => handleSaveClick(item['Transaction ID'])}><FiSave /></button>}
                      <button className="action-button cancel" onClick={handleCancelClick}><FiXCircle /></button>
                    </td>
                  )}
                </>
              ) : (
                <>
                  <td>{item.Date}</td>
                  <td>{item['Product Name']}</td>
                  <td>{item['Product Category']}</td>
                  <td>{item['Units Sold']}</td>
                  <td>${typeof item['Unit Price'] === 'number' ? item['Unit Price'].toFixed(2) : item['Unit Price']}</td>
                  <td>${typeof item['Total Revenue'] === 'number' ? item['Total Revenue'].toFixed(2) : item['Total Revenue']}</td>
                  <td>{item['Payment Method']}</td>
                  <td>
                    <div>{item['Customer Phone'] || '-'}</div>
                    <div>{item['Customer Email'] || '-'}</div>
                  </td>
                  {(onDelete || onUpdate) && (
                    <td className="actions-cell">
                      {onUpdate && <button className="action-button edit" onClick={() => handleEditClick(item)}><FiEdit /></button>}
                      {onDelete && <button className="action-button delete" onClick={() => onDelete(item['Transaction ID'])}><FiTrash2 /></button>}
                    </td>
                  )}
                </>
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
};

export default TransactionsTable;
