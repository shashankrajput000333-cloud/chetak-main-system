import { useState, FormEvent } from "react";
import { useNavigate, Link } from "react-router-dom";
import { Button, Input, Card } from "@/components/ui";
import { useAuthStore } from "@/stores/authStore";
import { authApi } from "@/lib/api";
import { LogIn } from "lucide-react";

export default function LoginPage() {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const login = useAuthStore((s) => s.login);
  const navigate = useNavigate();

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const res = await authApi.login(username, password);
      login(res.data.access_token, username, res.data.role ?? "viewer");
      navigate("/");
    } catch {
      setError("Invalid credentials");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-surface-900 px-4">
      <Card className="w-full max-w-md">
        <div className="mb-8 flex flex-col items-center gap-2">
          <h1 className="text-2xl font-bold text-slate-100">Chetak</h1>
          <p className="text-sm text-slate-400">Trading Platform</p>
        </div>
        <form onSubmit={handleSubmit} className="flex flex-col gap-4">
          <Input
            label="Username"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            placeholder="Enter username"
            autoComplete="username"
            required
          />
          <Input
            label="Password"
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="Enter password"
            autoComplete="current-password"
            required
          />
          {error && (
            <p className="text-sm text-red-500" role="alert">
              {error}
            </p>
          )}
          <Button type="submit" loading={loading} className="mt-2 w-full">
            <LogIn className="h-4 w-4" aria-hidden />
            Sign In
          </Button>
        </form>
        <p className="mt-6 text-center text-sm text-slate-400">
          Don&apos;t have an account?{" "}
          <Link
            to="/register"
            className="font-medium text-indigo-400 hover:text-indigo-300"
          >
            Register
          </Link>
        </p>
      </Card>
    </div>
  );
}
