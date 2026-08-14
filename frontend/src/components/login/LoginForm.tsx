import { useEffect, useState, type FormEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import { ApiError, checkHealth } from '../../api/client';
import { useAuth } from '../../auth/AuthContext';
import BrandLogo from '../BrandLogo';
import { IconAlert, IconEye, IconEyeOff, IconLock, IconMail } from './icons';

const REMEMBER_KEY = 'ams.rememberedEmail';

export default function LoginForm() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [remember, setRemember] = useState(true);
  const [showPassword, setShowPassword] = useState(false);
  const [capsLock, setCapsLock] = useState(false);
  const [error, setError] = useState('');
  const [errorStatus, setErrorStatus] = useState<number | null>(null);
  const [resetHint, setResetHint] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    const saved = localStorage.getItem(REMEMBER_KEY);
    if (saved) {
      setEmail(saved);
      setRemember(true);
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    void checkHealth().then((health) => {
      if (cancelled || health.ok) return;
      setError(health.message);
      setErrorStatus(health.status);
    });
    return () => {
      cancelled = true;
    };
  }, []);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError('');
    setErrorStatus(null);
    setResetHint(false);
    setSubmitting(true);
    try {
      await login(email, password);
      if (remember) localStorage.setItem(REMEMBER_KEY, email.trim());
      else localStorage.removeItem(REMEMBER_KEY);
      navigate('/');
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
        setErrorStatus(err.status);
      } else {
        setError(err instanceof Error ? err.message : 'Sign in failed.');
        setErrorStatus(null);
      }
    } finally {
      setSubmitting(false);
    }
  }

  const credentialsError = errorStatus === 401;

  return (
    <div className="login-panel">
      <span className="login-panel-glow" aria-hidden="true" />
      <header className="login-panel-header">
        <span className="login-logo-mobile">
          <BrandLogo size={36} />
        </span>
        <p className="login-panel-kicker">Asset operations</p>
        <h2>Welcome back</h2>
        <p>Sign in to access your asset operations workspace.</p>
      </header>

      <form className="login-form" onSubmit={onSubmit} noValidate>
        {error ? (
          <div className={`login-alert${credentialsError ? '' : ' is-status'}`} role="alert">
            <IconAlert />
            <span>{error}</span>
          </div>
        ) : null}

        <label className="login-field">
          Email
          <span className={`login-control${credentialsError ? ' has-error' : ''}`}>
            <span className="login-control-icon" aria-hidden="true">
              <IconMail />
            </span>
            <input
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="name@company.com"
              autoComplete="username"
              autoFocus
              required
            />
          </span>
        </label>

        <label className="login-field">
          Password
          <span className={`login-control${credentialsError ? ' has-error' : ''}`}>
            <span className="login-control-icon" aria-hidden="true">
              <IconLock />
            </span>
            <input
              type={showPassword ? 'text' : 'password'}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              onKeyUp={(e) => setCapsLock(e.getModifierState('CapsLock'))}
              onKeyDown={(e) => setCapsLock(e.getModifierState('CapsLock'))}
              placeholder="Enter your password"
              autoComplete="current-password"
              required
            />
            <button
              type="button"
              className="login-visibility"
              onClick={() => setShowPassword((v) => !v)}
              aria-label={showPassword ? 'Hide password' : 'Show password'}
            >
              {showPassword ? <IconEyeOff /> : <IconEye />}
            </button>
          </span>
        </label>

        {capsLock ? (
          <p className="login-caps" role="status">
            Caps Lock is on
          </p>
        ) : null}

        <div className="login-toolbar">
          <label className="login-remember">
            <input
              type="checkbox"
              checked={remember}
              onChange={(e) => setRemember(e.target.checked)}
            />
            Remember me
          </label>
          <button
            type="button"
            className="login-forgot"
            onClick={() => setResetHint(true)}
          >
            Forgot password?
          </button>
        </div>

        {resetHint ? (
          <p className="login-reset-hint" role="status">
            Password resets are handled by your IT administrator.
          </p>
        ) : null}

        <button className="login-submit" type="submit" disabled={submitting}>
          {submitting ? (
            <>
              <span className="login-spinner" aria-hidden="true" />
              Signing in…
            </>
          ) : (
            'Sign In'
          )}
        </button>
      </form>
    </div>
  );
}
