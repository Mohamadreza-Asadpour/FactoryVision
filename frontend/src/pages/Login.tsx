import { useEffect, useState, type FormEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import { Factory, Loader2, LogIn, ScanLine } from 'lucide-react';
import { useAuth } from '@/store/auth';
import { ApiError } from '@/api/client';
import type { Role } from '@/api/types';

const DEMO_ACCOUNTS: Array<{ role: Role; username: string; password: string }> = [
  { role: 'admin', username: 'admin', password: 'admin123' },
  { role: 'operator', username: 'operator', password: 'operator123' },
  { role: 'viewer', username: 'viewer', password: 'viewer123' },
];

export function LoginPage(): JSX.Element {
  const { auth, login } = useAuth();
  const navigate = useNavigate();
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (auth !== null) navigate('/', { replace: true });
  }, [auth, navigate]);

  const submit = async (e: FormEvent): Promise<void> => {
    e.preventDefault();
    if (busy) return;
    setError(null);
    setBusy(true);
    try {
      await login(username.trim(), password);
      navigate('/', { replace: true });
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : 'Sign-in failed. Check your credentials and try again.',
      );
    } finally {
      setBusy(false);
    }
  };

  const fillDemo = (user: string, pass: string): void => {
    setUsername(user);
    setPassword(pass);
    setError(null);
  };

  return (
    <div className="min-h-screen bg-navy text-ink flex items-center justify-center p-4">
      <div className="w-full max-w-sm">
        {/* Logo mark */}
        <div className="flex flex-col items-center mb-6">
          <div className="relative w-16 h-16 rounded-md bg-panel border border-edge flex items-center justify-center mb-3">
            <Factory size={34} className="text-dim" strokeWidth={1.4} aria-hidden />
            <ScanLine size={20} className="absolute -right-1 -bottom-1 text-accent" aria-hidden />
            <span className="absolute inset-x-2 top-3 h-px bg-accent/40" aria-hidden />
          </div>
          <h1 className="text-xl font-bold tracking-tight">FactoryVision AI</h1>
          <p className="text-xs text-mute mt-1">Industrial AI quality inspection platform</p>
        </div>

        {/* Login card */}
        <form
          onSubmit={submit}
          className="bg-panel border border-edge rounded-md p-5 space-y-4"
          aria-label="Sign in"
        >
          <div className="space-y-1">
            <label htmlFor="login-username" className="text-[11px] font-semibold uppercase tracking-wider text-dim">
              Username
            </label>
            <input
              id="login-username"
              type="text"
              autoComplete="username"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              required
              className="w-full bg-navy border border-edge rounded px-3 py-2 text-sm text-ink placeholder:text-mute focus:outline-none focus:border-accent transition-colors"
              placeholder="e.g. admin"
            />
          </div>
          <div className="space-y-1">
            <label htmlFor="login-password" className="text-[11px] font-semibold uppercase tracking-wider text-dim">
              Password
            </label>
            <input
              id="login-password"
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              className="w-full bg-navy border border-edge rounded px-3 py-2 text-sm text-ink placeholder:text-mute focus:outline-none focus:border-accent transition-colors"
              placeholder="••••••••"
            />
          </div>

          {error !== null && (
            <div
              role="alert"
              className="bg-fail/10 border border-fail/40 text-fail text-xs rounded px-3 py-2"
            >
              {error}
            </div>
          )}

          <button
            type="submit"
            disabled={busy}
            className="w-full flex items-center justify-center gap-2 bg-accent text-navy font-semibold text-sm rounded py-2.5 hover:bg-accent/85 transition-colors disabled:opacity-60"
          >
            {busy ? <Loader2 size={15} className="animate-spin" /> : <LogIn size={15} />}
            {busy ? 'Signing in…' : 'Sign in'}
          </button>
        </form>

        {/* Demo credentials */}
        <div className="mt-4 bg-panel border border-edge rounded-md p-3">
          <div className="text-[10px] font-semibold uppercase tracking-wider text-mute mb-2">
            Demo accounts — click to fill
          </div>
          <ul className="space-y-1.5">
            {DEMO_ACCOUNTS.map((acc) => (
              <li key={acc.username}>
                <button
                  type="button"
                  onClick={() => fillDemo(acc.username, acc.password)}
                  className="w-full flex items-center justify-between gap-2 px-2 py-1.5 border border-edge/70 rounded hover:border-mute transition-colors text-left"
                >
                  <span className="font-mono text-xs text-ink">{acc.username}</span>
                  <span className="font-mono text-[11px] text-mute">{acc.password}</span>
                  <span className="text-[10px] uppercase tracking-wider text-dim">{acc.role}</span>
                </button>
              </li>
            ))}
          </ul>
        </div>

        <p className="text-[10px] text-mute text-center mt-4">
          Demo mode — simulated camera, PLC and CV engine. Do not use in production.
        </p>
      </div>
    </div>
  );
}
