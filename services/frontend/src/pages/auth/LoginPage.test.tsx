/**
 * Tests for LoginPage.
 */
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@/test/utils/render";
import LoginPage from "./LoginPage";
import { useAuthStore } from "@/stores/authStore";

// Mock navigation
const mockNavigate = vi.fn();
vi.mock("react-router-dom", async () => {
  const actual = await vi.importActual("react-router-dom");
  return {
    ...actual,
    useNavigate: () => mockNavigate,
  };
});

describe("LoginPage", () => {
  beforeEach(() => {
    mockNavigate.mockClear();
    useAuthStore.setState({
      token: null,
      username: null,
      role: "viewer",
      isAuthenticated: false,
    });
  });

  describe("rendering", () => {
    it("should render login form", () => {
      render(<LoginPage />);

      expect(screen.getByText("Chetak")).toBeInTheDocument();
      expect(screen.getByText("Trading Platform")).toBeInTheDocument();
      expect(screen.getByLabelText(/username/i)).toBeInTheDocument();
      expect(screen.getByLabelText(/password/i)).toBeInTheDocument();
      expect(screen.getByRole("button", { name: /sign in/i })).toBeInTheDocument();
    });

    it("should render register link", () => {
      render(<LoginPage />);

      expect(screen.getByText(/don't have an account/i)).toBeInTheDocument();
      expect(screen.getByRole("link", { name: /register/i })).toHaveAttribute(
        "href",
        "/register"
      );
    });
  });

  describe("form validation", () => {
    it("should require username and password", () => {
      render(<LoginPage />);

      const usernameInput = screen.getByLabelText(/username/i);
      const passwordInput = screen.getByLabelText(/password/i);

      expect(usernameInput).toBeRequired();
      expect(passwordInput).toBeRequired();
    });
  });

  describe("form submission", () => {
    it("should handle successful login", async () => {
      render(<LoginPage />);

      fireEvent.change(screen.getByLabelText(/username/i), {
        target: { value: "admin" },
      });
      fireEvent.change(screen.getByLabelText(/password/i), {
        target: { value: "admin123" },
      });

      fireEvent.click(screen.getByRole("button", { name: /sign in/i }));

      await waitFor(() => {
        expect(mockNavigate).toHaveBeenCalledWith("/");
      });
    });

    it("should show error on invalid credentials", async () => {
      render(<LoginPage />);

      fireEvent.change(screen.getByLabelText(/username/i), {
        target: { value: "invalid" },
      });
      fireEvent.change(screen.getByLabelText(/password/i), {
        target: { value: "wrong" },
      });

      fireEvent.click(screen.getByRole("button", { name: /sign in/i }));

      await waitFor(() => {
        expect(screen.getByRole("alert")).toHaveTextContent("Invalid credentials");
      });
    });

    it("should show loading state during submission", async () => {
      render(<LoginPage />);

      fireEvent.change(screen.getByLabelText(/username/i), {
        target: { value: "admin" },
      });
      fireEvent.change(screen.getByLabelText(/password/i), {
        target: { value: "admin123" },
      });

      fireEvent.click(screen.getByRole("button", { name: /sign in/i }));

      // Button should be disabled during loading
      expect(screen.getByRole("button")).toBeDisabled();
    });
  });

  describe("store integration", () => {
    it("should update auth store on successful login", async () => {
      render(<LoginPage />);

      fireEvent.change(screen.getByLabelText(/username/i), {
        target: { value: "admin" },
      });
      fireEvent.change(screen.getByLabelText(/password/i), {
        target: { value: "admin123" },
      });

      fireEvent.click(screen.getByRole("button", { name: /sign in/i }));

      await waitFor(() => {
        const state = useAuthStore.getState();
        expect(state.isAuthenticated).toBe(true);
        expect(state.username).toBe("admin");
      });
    });
  });
});
