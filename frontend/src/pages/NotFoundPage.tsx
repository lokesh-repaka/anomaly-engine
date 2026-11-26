import { useNavigate } from 'react-router-dom';
import { AlertCircle, ArrowLeft } from 'lucide-react';
import { Button } from '../components/ui/Button';

export function NotFoundPage() {
  const navigate = useNavigate();

  return (
    <div
      style={{
        minHeight: '80vh',
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        justifyContent: 'center',
        textAlign: 'center',
        padding: '32px',
      }}
    >
      <AlertCircle size={48} className="text-muted" style={{ marginBottom: '16px' }} />
      <h1 style={{ fontSize: '28px', color: 'var(--text-primary)', marginBottom: '8px' }}>
        404 — Page Not Found
      </h1>
      <p style={{ color: 'var(--text-secondary)', marginBottom: '24px', maxWidth: '420px' }}>
        The requested resource path does not exist in the Anomaly Detection Console.
      </p>
      <Button variant="primary" onClick={() => navigate('/')} icon={<ArrowLeft size={16} />}>
        Return to Dashboard
      </Button>
    </div>
  );
}
