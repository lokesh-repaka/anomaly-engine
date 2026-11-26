import { createContext, useContext, useState, useCallback, type ReactNode } from 'react';

interface TenantContextType {
  tenantId: string;
  setTenantId: (id: string) => void;
  availableTenants: string[];
}

const TenantContext = createContext<TenantContextType | null>(null);

const DEFAULT_TENANTS = ['default-tenant', 'tenant-alpha', 'tenant-beta', 'fintech-corp'];

export function TenantProvider({ children }: { children: ReactNode }) {
  const [tenantId, setTenantIdState] = useState<string>(() => {
    return localStorage.getItem('tenant_id') || 'default-tenant';
  });

  const setTenantId = useCallback((id: string) => {
    localStorage.setItem('tenant_id', id);
    setTenantIdState(id);
  }, []);

  return (
    <TenantContext.Provider
      value={{
        tenantId,
        setTenantId,
        availableTenants: DEFAULT_TENANTS,
      }}
    >
      {children}
    </TenantContext.Provider>
  );
}

export function useTenant() {
  const ctx = useContext(TenantContext);
  if (!ctx) throw new Error('useTenant must be used within TenantProvider');
  return ctx;
}
