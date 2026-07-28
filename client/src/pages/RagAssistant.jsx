import React, { useState, useEffect } from 'react';
import api from '../api';
import './RagAssistant.css';

const RagAssistant = () => {
  const [query, setQuery] = useState('');
  const [answer, setAnswer] = useState('');
  const [sql, setSql] = useState('');
  const [rows, setRows] = useState([]);
  const [columns, setColumns] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [geminiStatus, setGeminiStatus] = useState(null); // null | true | false

  useEffect(() => {
    api.get('/config')
      .then(res => setGeminiStatus(res.data.geminiConfigured))
      .catch(() => setGeminiStatus(false));
  }, []);

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!query.trim()) return;
    try {
      setLoading(true);
      setError(null);
      setAnswer('');
      setSql('');
      setRows([]);
      setColumns([]);
      const response = await api.post('/assistant/query', { query });
      if (response.data.error) {
        setError(response.data.error);
      } else {
        setAnswer(response.data.answer || '');
        setSql(response.data.sql || '');
        setRows(response.data.rows || []);
        setColumns(response.data.columns || []);
      }
    } catch (err) {
      const msg = err.response?.data?.error || 'Failed to query the assistant.';
      setError(msg);
    } finally {
      setLoading(false);
    }
  };

  const EXAMPLE_PROMPTS = [
    'What are the top 5 best-selling products?',
    'Show me total revenue by product category',
    'Which customers spent the most this year?',
    'List all products with low stock',
  ];

  return (
    <div className="rag-page">
      <div className="rag-header">
        <h2>Store Brain Assistant</h2>
        <p>Ask in natural language — Gemini will generate SQL, query MySQL, and summarize the results.</p>
        {geminiStatus !== null && (
          <span className={`gemini-badge ${geminiStatus ? 'gemini-on' : 'gemini-off'}`}>
            {geminiStatus ? '✦ Gemini AI Active' : '⚠ Gemini not configured — using fallback SQL'}
          </span>
        )}
      </div>

      <form className="rag-form" onSubmit={handleSubmit}>
        <textarea
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="e.g. What are my top 5 best-selling products this month?"
          rows={4}
        />
        <div className="rag-form-actions">
          <button type="submit" disabled={loading}>
            {loading ? 'Thinking...' : 'Ask Gemini'}
          </button>
        </div>
      </form>

      <div className="example-prompts">
        <span className="example-label">Try:</span>
        {EXAMPLE_PROMPTS.map((p) => (
          <button
            key={p}
            className="example-chip"
            onClick={() => setQuery(p)}
            type="button"
          >
            {p}
          </button>
        ))}
      </div>

      {error && (
        <div className="rag-error">
          <strong>Error:</strong> {error}
        </div>
      )}

      {answer && (
        <section className="rag-answer">
          <h3>✦ Gemini's Answer</h3>
          <p>{answer}</p>
        </section>
      )}

      {sql && (
        <section className="rag-answer">
          <h3>Generated SQL</h3>
          <pre className="sql-block">{sql}</pre>
        </section>
      )}

      {rows.length > 0 && (
        <section className="rag-matches">
          <h3>Results ({rows.length} row{rows.length !== 1 ? 's' : ''})</h3>
          <div className="results-table-wrap">
            <table className="results-table">
              <thead>
                <tr>
                  {columns.map((column) => (
                    <th key={column}>{column}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.map((row, index) => (
                  <tr key={index}>
                    {columns.map((column) => (
                      <td key={column}>{String(row[column] ?? '-')}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </div>
  );
};

export default RagAssistant;
