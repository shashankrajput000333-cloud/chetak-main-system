import api from "../client";
import {
  LoginRequest,
  RegisterRequest,
  AuthResponse,
  RefreshResponse,
  User,
  AuthResponseSchema,
  RefreshResponseSchema,
  UserSchema,
} from "../schemas";

export const authApi = {
  /**
   * Login with username and password
   */
  async login(credentials: LoginRequest): Promise<AuthResponse> {
    const response = await api.post<AuthResponse>("/auth/login", credentials);
    return AuthResponseSchema.parse(response.data);
  },

  /**
   * Register a new user
   */
  async register(data: RegisterRequest): Promise<AuthResponse> {
    const response = await api.post<AuthResponse>("/auth/register", data);
    return AuthResponseSchema.parse(response.data);
  },

  /**
   * Refresh access token
   */
  async refresh(): Promise<RefreshResponse> {
    const response = await api.post<RefreshResponse>("/auth/refresh");
    return RefreshResponseSchema.parse(response.data);
  },

  /**
   * Logout (revoke refresh token)
   */
  async logout(): Promise<void> {
    await api.post("/auth/logout");
  },

  /**
   * Get current user info
   */
  async me(): Promise<User> {
    const response = await api.get<User>("/auth/me");
    return UserSchema.parse(response.data);
  },

  /**
   * Verify trading PIN
   */
  async verifyPin(pin: string): Promise<{ valid: boolean }> {
    const response = await api.post<{ valid: boolean }>("/auth/verify-pin", {
      pin,
    });
    return response.data;
  },
};
