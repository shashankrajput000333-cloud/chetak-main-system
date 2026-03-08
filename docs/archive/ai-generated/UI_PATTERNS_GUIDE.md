> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# 🎨 UI Patterns & Best Practices Guide

**Date**: 2026-01-25  
**Status**: ✅ **Documented**

---

## 📋 Overview

This guide documents the UI patterns and best practices used throughout the application.

---

## 🏗️ Architecture Patterns

### 1. Service Layer Pattern

```
┌─────────────────────────────────────────┐
│         Components/Pages                │
│  (React Components - UI Only)           │
└──────────────┬──────────────────────────┘
               │
               ▼
┌─────────────────────────────────────────┐
│      UnifiedAPIService                  │
│  (Single API Integration Layer)        │
│  - Error Handling                       │
│  - Caching                              │
│  - Request Transformation               │
└──────────────┬──────────────────────────┘
               │
               ▼
┌─────────────────────────────────────────┐
│         apiClient (Axios)               │
│  (HTTP Client with Interceptors)        │
└─────────────────────────────────────────┘
```

**Benefits**:
- Single source of truth for API calls
- Consistent error handling
- Automatic caching
- Easy to maintain and update

### 2. State Management Pattern

```
┌─────────────────────────────────────────┐
│      Zustand Stores                     │
│  - authStore (auth state)               │
│  - (other stores as needed)             │
└──────────────┬──────────────────────────┘
               │
               ▼
┌─────────────────────────────────────────┐
│      React Query                        │
│  - Server state caching                 │
│  - Automatic refetching                 │
│  - Background updates                   │
└──────────────┬──────────────────────────┘
               │
               ▼
┌─────────────────────────────────────────┐
│      Components                         │
│  - Use hooks from stores                │
│  - Use React Query hooks                │
└─────────────────────────────────────────┘
```

**Benefits**:
- Clear separation of concerns
- Automatic cache management
- Optimistic updates
- Background synchronization

### 3. Navigation Pattern

```
┌─────────────────────────────────────────┐
│      App.tsx (Router)                    │
│  - Route definitions                    │
│  - PrivateRoute wrapper                 │
└──────────────┬──────────────────────────┘
               │
               ▼
┌─────────────────────────────────────────┐
│      AuthProvider                        │
│  - Token expiration monitoring          │
│  - Global auth state sync               │
└──────────────┬──────────────────────────┘
               │
               ▼
┌─────────────────────────────────────────┐
│      PrivateRoute                       │
│  - Auth check                          │
│  - Redirect handling                    │
└──────────────┬──────────────────────────┘
               │
               ▼
┌─────────────────────────────────────────┐
│      Layout                             │
│  - Navigation menu                      │
│  - Header with user info                │
└─────────────────────────────────────────┘
```

**Benefits**:
- Centralized auth checking
- Automatic redirect handling
- Token expiration monitoring
- Consistent navigation flow

---

## 📝 Component Patterns

### Pattern 1: Data Fetching Component

```typescript
import { useQuery } from '@tanstack/react-query';
import unifiedAPI from '../../services/UnifiedAPIService';

export default function MyComponent() {
  const { data, isLoading, error } = useQuery({
    queryKey: ['resource'],
    queryFn: () => unifiedAPI.getResource(),
    refetchInterval: 5000, // Optional: auto-refresh
  });

  if (isLoading) return <LoadingSpinner />;
  if (error) return <ErrorMessage error={error} />;

  return <DataDisplay data={data} />;
}
```

### Pattern 2: Mutation Component

```typescript
import { useMutation, useQueryClient } from '@tanstack/react-query';
import unifiedAPI from '../../services/UnifiedAPIService';
import toast from 'react-hot-toast';

export default function CreateForm() {
  const queryClient = useQueryClient();

  const mutation = useMutation({
    mutationFn: (data) => unifiedAPI.createResource(data),
    onSuccess: () => {
      toast.success('Created successfully');
      queryClient.invalidateQueries({ queryKey: ['resource'] });
    },
    // Error handling is automatic via UnifiedAPIService
  });

  const handleSubmit = (data) => {
    mutation.mutate(data);
  };

  return <Form onSubmit={handleSubmit} loading={mutation.isPending} />;
}
```

### Pattern 3: Protected Component

```typescript
import { useAuthStore } from '../../stores/authStore';

export default function ProtectedComponent() {
  const { isAuthenticated, token, isTokenExpired } = useAuthStore();

  if (!isAuthenticated || isTokenExpired()) {
    return <Navigate to="/login" />;
  }

  return <ComponentContent />;
}
```

---

## 🎯 Best Practices

### ✅ DO

1. **Use UnifiedAPIService** for all API calls
2. **Use React Query** for server state management
3. **Use Zustand** for client state (auth, UI state)
4. **Handle errors** - UnifiedAPIService handles automatically
5. **Show loading states** - Use `isLoading` from React Query
6. **Invalidate queries** after mutations
7. **Use Error Boundaries** for component-level errors
8. **Follow naming conventions** - Components use PascalCase
9. **Keep components focused** - Single responsibility
10. **Use TypeScript** - Type everything

### ❌ DON'T

1. **Don't use deprecated APIs** - Use UnifiedAPIService
2. **Don't duplicate error handling** - UnifiedAPIService handles it
3. **Don't mix concerns** - Separate UI and business logic
4. **Don't ignore loading states** - Always show loading indicators
5. **Don't forget to invalidate queries** - Keep cache fresh
6. **Don't use inline styles** - Use Material-UI sx prop or CSS modules
7. **Don't hardcode values** - Use constants or config
8. **Don't skip TypeScript types** - Type everything

---

## 🔧 Common Utilities

### Error Handling

```typescript
import { handleErrorWithToast, getUserFriendlyMessage } from '../../utils/errorHandler';

// Automatic toast
handleErrorWithToast(error);

// Get message without toast
const message = getUserFriendlyMessage(error);
```

### Formatting

```typescript
// Currency
const formatted = new Intl.NumberFormat('en-IN', {
  style: 'currency',
  currency: 'INR',
}).format(amount);

// Date
const formatted = new Date(date).toLocaleDateString('en-IN');
```

### Validation

```typescript
import { z } from 'zod';

const schema = z.object({
  name: z.string().min(1, 'Name is required'),
  email: z.string().email('Invalid email'),
});
```

---

## 📚 File Structure

```
frontend/src/
├── api/                    # API client and deprecated endpoints
├── components/             # Reusable components
│   ├── common/            # Common components (ErrorBoundary, LoadingSpinner)
│   ├── dashboard/        # Dashboard-specific components
│   └── hybrid-bot/       # Bot-related components
├── hooks/                 # Custom React hooks
├── pages/                 # Page components
├── services/              # Service layer (UnifiedAPIService)
├── stores/                # Zustand stores
├── utils/                 # Utility functions
└── App.tsx               # Main app component with routing
```

---

## 🎨 Styling Patterns

### Material-UI Theme

```typescript
// Use theme colors
sx={{ color: 'primary.main', bgcolor: 'background.paper' }}

// Use theme spacing
sx={{ p: 2, m: 1, gap: 2 }}
```

### Dark Theme

```typescript
// Dark theme colors
sx={{ 
  bgcolor: '#1a1a1a', 
  color: '#00ff00',
  border: '1px solid #333'
}}
```

---

## ✅ Status

- ✅ Service Layer Pattern implemented
- ✅ State Management Pattern implemented
- ✅ Navigation Pattern implemented
- ✅ Component Patterns documented
- ✅ Best Practices documented
- ✅ File Structure documented

---

**Last Updated**: 2026-01-25
