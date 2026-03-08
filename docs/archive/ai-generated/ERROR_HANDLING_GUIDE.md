> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# 🛡️ Error Handling Guide

**Date**: 2026-01-25  
**Status**: ✅ **Standardized**

---

## 📋 Overview

This guide documents the standardized error handling approach used throughout the application.

---

## 🎯 Error Handling Strategy

### 1. Centralized Error Handling

All API errors are handled centrally through:
- **UnifiedAPIService** - Handles API-level errors
- **errorHandler utility** - Provides consistent error messages
- **Error Boundaries** - Catches React component errors

### 2. Error Types

```typescript
enum ErrorType {
  NETWORK = 'NETWORK_ERROR',      // No response from server
  AUTH = 'AUTH_ERROR',            // 401, 403
  VALIDATION = 'VALIDATION_ERROR', // 400
  SERVER = 'SERVER_ERROR',        // 500+
  CLIENT = 'CLIENT_ERROR',        // 400-499 (except auth)
  UNKNOWN = 'UNKNOWN_ERROR',      // Unknown errors
}
```

---

## 🔧 Usage Patterns

### Pattern 1: Using UnifiedAPIService (Recommended)

UnifiedAPIService automatically handles errors and shows toast notifications:

```typescript
import unifiedAPI from '../../services/UnifiedAPIService';

try {
  const data = await unifiedAPI.listBots();
  // Handle success
} catch (error) {
  // Error already handled by UnifiedAPIService
  // Toast notification already shown
  // You can still access error details if needed
  console.error('Failed to load bots:', error);
}
```

### Pattern 2: Custom Error Handling

For custom error handling, use the error handler utility:

```typescript
import { handleErrorWithToast, getUserFriendlyMessage } from '../../utils/errorHandler';

try {
  const data = await someApiCall();
} catch (error) {
  // Option 1: Show toast automatically
  const apiError = handleErrorWithToast(error);
  
  // Option 2: Get message without toast
  const message = getUserFriendlyMessage(error);
  setError(message);
  
  // Option 3: Custom messages for specific status codes
  const apiError = handleErrorWithToast(error, {
    404: 'Resource not found. Please check the ID.',
    429: 'Too many requests. Please wait a moment.',
  });
}
```

### Pattern 3: React Query Error Handling

React Query provides built-in error handling:

```typescript
import { useQuery, useMutation } from '@tanstack/react-query';
import unifiedAPI from '../../services/UnifiedAPIService';

// Query with error handling
const { data, error, isLoading } = useQuery({
  queryKey: ['bots'],
  queryFn: () => unifiedAPI.listBots(),
  onError: (error) => {
    // Error already handled by UnifiedAPIService
    // Additional custom handling if needed
    console.error('Query error:', error);
  },
});

// Mutation with error handling
const mutation = useMutation({
  mutationFn: (data) => unifiedAPI.createBot(data),
  onError: (error) => {
    // Error already handled by UnifiedAPIService
    // Additional custom handling if needed
    console.error('Mutation error:', error);
  },
});
```

---

## 📝 Error Messages

### Standard Messages

| Status | Default Message |
|--------|----------------|
| 400 | Invalid request |
| 401 | Session expired. Please login again. |
| 403 | Access denied. You don't have permission. |
| 404 | Resource not found |
| 429 | Too many requests. Please wait a moment. |
| 500+ | Server error. Please try again later. |
| Network | Network error. Check your connection. |

### Custom Messages

You can provide custom messages for specific status codes:

```typescript
const customMessages = {
  404: 'Bot not found. It may have been deleted.',
  429: 'Rate limit exceeded. Please wait 5 minutes.',
};

handleErrorWithToast(error, customMessages);
```

---

## 🔄 Retry Logic

### Checking if Error is Retryable

```typescript
import { isRetryableError, getRetryDelay } from '../../utils/errorHandler';

if (isRetryableError(error)) {
  const delay = getRetryDelay(error, attemptNumber);
  setTimeout(() => {
    // Retry the operation
  }, delay);
}
```

### Retryable Errors

- Network errors (no response)
- Server errors (5xx)
- Rate limiting (429)

### Non-Retryable Errors

- Authentication errors (401, 403)
- Validation errors (400)
- Not found (404)

---

## 🎨 User Feedback

### Toast Notifications

UnifiedAPIService automatically shows toast notifications for errors:

```typescript
// Automatic toast shown
await unifiedAPI.listBots();
```

### Inline Errors

For form validation and field-level errors:

```typescript
const [error, setError] = useState<string | null>(null);

try {
  await unifiedAPI.createBot(data);
} catch (err) {
  const message = getUserFriendlyMessage(err);
  setError(message); // Show inline error
}
```

### Error Boundaries

React Error Boundaries catch component errors:

```typescript
<ErrorBoundary componentName="BotManagement">
  <BotManagementView />
</ErrorBoundary>
```

---

## 📋 Best Practices

### ✅ DO

1. **Use UnifiedAPIService** for all API calls
2. **Let UnifiedAPIService handle errors** - it shows toast automatically
3. **Use errorHandler utility** for custom error handling
4. **Provide custom messages** for user-facing errors
5. **Log errors** for debugging: `console.error('Error:', error)`
6. **Use Error Boundaries** for component-level error catching

### ❌ DON'T

1. **Don't duplicate error handling** - UnifiedAPIService already handles it
2. **Don't show multiple toasts** for the same error
3. **Don't expose technical details** to users
4. **Don't ignore errors** - always handle them appropriately
5. **Don't use try-catch unnecessarily** - React Query handles errors

---

## 🔍 Debugging

### Logging Errors

```typescript
try {
  await unifiedAPI.listBots();
} catch (error) {
  console.error('Error details:', {
    message: error.message,
    status: error.response?.status,
    data: error.response?.data,
    code: error.code,
  });
}
```

### Error Details

The error handler provides detailed error information:

```typescript
const apiError = handleErrorSilent(error);
console.log({
  message: apiError.message,    // User-friendly message
  code: apiError.code,           // Error type code
  status: apiError.status,       // HTTP status code
  details: apiError.details,     // Full error response
});
```

---

## 📚 Examples

### Example 1: Simple API Call

```typescript
import unifiedAPI from '../../services/UnifiedAPIService';

const loadBots = async () => {
  try {
    const bots = await unifiedAPI.listBots();
    setBots(bots);
  } catch (error) {
    // Error already handled by UnifiedAPIService
    // Toast notification shown automatically
    console.error('Failed to load bots:', error);
  }
};
```

### Example 2: Custom Error Handling

```typescript
import { handleErrorWithToast } from '../../utils/errorHandler';

const deleteBot = async (botId: number) => {
  try {
    await unifiedAPI.deleteBot(botId);
    toast.success('Bot deleted successfully');
  } catch (error) {
    const apiError = handleErrorWithToast(error, {
      404: 'Bot not found. It may have been deleted.',
    });
    // Additional handling if needed
  }
};
```

### Example 3: React Query with Custom Error

```typescript
const { data, error } = useQuery({
  queryKey: ['bot', botId],
  queryFn: () => unifiedAPI.getBot(botId),
  onError: (error) => {
    // UnifiedAPIService already handled the error
    // Custom handling for this specific query
    if (error.response?.status === 404) {
      navigate('/bots');
    }
  },
});
```

---

## ✅ Status

- ✅ Error handling standardized
- ✅ UnifiedAPIService handles all API errors
- ✅ Error handler utility created
- ✅ Error Boundaries implemented
- ✅ Documentation complete

---

**Last Updated**: 2026-01-25
