import React from 'react';
import { BrowserRouter, Routes, Route } from 'react-router-dom';
import './App.css';

import Sidebar from './components/Sidebar';
import Topbar from './components/Topbar';
import Dashboard from './pages/Dashboard';
import Forecast from './pages/Forecast';
import Transactions from './pages/Transactions';
import Inventory from './pages/Inventory';
import Classification from './pages/Classification';
import Clustering from './pages/Clustering'; 
import Charts from './pages/Charts'; 
import RagAssistant from './pages/RagAssistant';
function App() {
  return (
    <BrowserRouter>
      <div className="app-container">
        <Sidebar />
        <div className="main-content">
          <Topbar />
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/transactions" element={<Transactions />} />
            <Route path="/inventory" element={<Inventory />} />
            <Route path="/forecast" element={<Forecast />} />
            <Route path="/classification" element={<Classification />} />
            <Route path="/clustering" element={<Clustering />} />
            <Route path="/charts" element={<Charts />} />
            <Route path="/rag" element={<RagAssistant />} />
          </Routes>
        </div>
      </div>
    </BrowserRouter>
  );
}

export default App;
