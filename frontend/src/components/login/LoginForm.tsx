import { useEffect, useState, type FormEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  ApiError,
  checkHealth,
  resetPasswordWithToken,
  sendResetOtp,
  takeSessionEndedNote,
  verifyResetOtp,
} from '../../api/client';
import { useAuth } from '../../auth/AuthContext';
import { passwordProblem } from '../../format';
import BrandLogo from '../BrandLogo';
import { IconAlert, IconEye, IconEyeOff, IconLock, IconMail } from './icons';

const REMEMBER_KEY = 'ams.rememberedEmail';
const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

type Step = 'login' | 'sendOtp' | 'enterOtp' | 'newPassword';

function isValidEmail(value: string) {
  return EMAIL_PATTERN.test(value.trim());
}

export default function LoginForm() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [step, setStep] = useState<Step>('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [otp, setOtp] = useState('');
  const [resetToken, setResetToken] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [remember, setRemember] = useState(true);
  const [showPassword, setShowPassword] = useState(false);
  const [showNewPassword, setShowNewPassword] = useState(false);
  const [capsLock, setCapsLock] = useState(false);
  const [error, setError] = useState('');
  const [errorStatus, setErrorStatus] = useState<number | null>(null);
  const [success, setSuccess] = useState('');
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    const saved = localStorage.getItem(REMEMBER_KEY);
    if (saved) {
      setEmail(saved);
      setRemember(true);
    }
  }, []);

  useEffect(() => {
    const ended = takeSessionEndedNote();
    if (ended) {
      setError(
        ended === 'idle'
          ? 'You were signed out after 30 minutes without activity. Please sign in again.'
          : 'Your session has ended, for example because it timed out or the password was changed. Please sign in again.',
      );
      setErrorStatus(null);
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

  function setCaughtError(err: unknown, fallback: string) {
    if (err instanceof ApiError) {
      setError(err.message);
      setErrorStatus(err.status);
    } else {
      setError(err instanceof Error ? err.message : fallback);
      setErrorStatus(null);
    }
  }

  function backToSignIn() {
    setStep('login');
    setOtp('');
    setResetToken('');
    setNewPassword('');
    setConfirmPassword('');
    setError('');
    setErrorStatus(null);
    setSubmitting(false);
  }

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError('');
    setErrorStatus(null);
    setSuccess('');
    setSubmitting(true);
    try {
      await login(email, password);
      if (remember) localStorage.setItem(REMEMBER_KEY, email.trim());
      else localStorage.removeItem(REMEMBER_KEY);
      navigate('/');
    } catch (err) {
      setCaughtError(err, 'Sign in failed.');
    } finally {
      setSubmitting(false);
    }
  }

  async function onForgotPassword() {
    setError('');
    setErrorStatus(null);
    setSuccess('');
    const trimmed = email.trim();
    if (!trimmed || !isValidEmail(trimmed)) {
      setError('Enter a valid login email.');
      setErrorStatus(400);
      return;
    }
    // The server never says whether an email has an account, so there is nothing to check here.
    setEmail(trimmed);
    setStep('sendOtp');
  }

  async function onSendOtp() {
    setError('');
    setErrorStatus(null);
    setSuccess('');
    const resending = step === 'enterOtp';
    setSubmitting(true);
    try {
      await sendResetOtp(email.trim());
      setOtp('');
      setStep('enterOtp');
      if (resending) setSuccess('A new code was requested. Use the latest code only.');
    } catch (err) {
      setCaughtError(err, 'Could not send the reset code.');
    } finally {
      setSubmitting(false);
    }
  }

  async function onVerifyOtp(e: FormEvent) {
    e.preventDefault();
    setError('');
    setErrorStatus(null);
    setSuccess('');
    if (!/^\d{6}$/.test(otp.trim())) {
      setError('Enter the 6-digit code from your email.');
      setErrorStatus(400);
      return;
    }
    setSubmitting(true);
    try {
      const result = await verifyResetOtp(email.trim(), otp.trim());
      setResetToken(result.reset_token);
      setNewPassword('');
      setConfirmPassword('');
      setStep('newPassword');
    } catch (err) {
      setCaughtError(err, 'Could not verify that code.');
    } finally {
      setSubmitting(false);
    }
  }

  async function onResetPassword(e: FormEvent) {
    e.preventDefault();
    setError('');
    setErrorStatus(null);
    setSuccess('');
    const problem = passwordProblem(newPassword);
    if (problem) {
      setError(problem);
      setErrorStatus(400);
      return;
    }
    if (newPassword !== confirmPassword) {
      setError('Passwords do not match.');
      setErrorStatus(400);
      return;
    }
    setSubmitting(true);
    try {
      await resetPasswordWithToken(resetToken, newPassword);
      setPassword('');
      setOtp('');
      setResetToken('');
      setNewPassword('');
      setConfirmPassword('');
      setStep('login');
      setSuccess('Password updated. Sign in with your new password.');
    } catch (err) {
      setCaughtError(err, 'Could not update the password.');
    } finally {
      setSubmitting(false);
    }
  }

  const credentialsError = step === 'login' && errorStatus === 401;
  const titles: Record<Step, { kicker: string; heading: string; copy: string }> = {
    login: {
      kicker: 'Asset operations',
      heading: 'Welcome back',
      copy: 'Sign in to access your asset operations workspace.',
    },
    sendOtp: {
      kicker: 'Password reset',
      heading: 'Send a reset code',
      copy: 'If this email belongs to an active account, we will send it a one-time code.',
    },
    enterOtp: {
      kicker: 'Password reset',
      heading: 'Enter the code',
      copy: `If ${email} belongs to an active account, a 6-digit code is on its way. Check your inbox and spam folder.`,
    },
    newPassword: {
      kicker: 'Password reset',
      heading: 'Set a new password',
      copy: 'Choose a new password for this login, then sign in again.',
    },
  };
  const title = titles[step];

  return (
    <div className="login-panel">
      <header className="login-panel-header">
        <span className="login-logo-mobile">
          <BrandLogo size={36} from="#7BAAC9" to="#7BAAC9" />
        </span>
        <p className="login-panel-kicker">{title.kicker}</p>
        <h2>{title.heading}</h2>
        <p>{title.copy}</p>
      </header>

      {step === 'login' ? (
        <form className="login-form" onSubmit={onSubmit} noValidate>
          {success ? (
            <div className="login-alert is-success" role="status">
              <IconAlert />
              <span>{success}</span>
            </div>
          ) : null}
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
              onClick={() => void onForgotPassword()}
              disabled={submitting}
            >
              Forgot password?
            </button>
          </div>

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
      ) : null}

      {step === 'sendOtp' ? (
        <form
          className="login-form"
          onSubmit={(e) => {
            e.preventDefault();
            void onSendOtp();
          }}
        >
          {error ? (
            <div className="login-alert is-status" role="alert">
              <IconAlert />
              <span>{error}</span>
            </div>
          ) : null}

          <label className="login-field">
            Login email
            <span className="login-control">
              <span className="login-control-icon" aria-hidden="true">
                <IconMail />
              </span>
              <input type="email" value={email} readOnly />
            </span>
          </label>

          <button className="login-submit" type="submit" disabled={submitting}>
            {submitting ? (
              <>
                <span className="login-spinner" aria-hidden="true" />
                Sending…
              </>
            ) : (
              'Send OTP'
            )}
          </button>
          <button type="button" className="login-back" onClick={backToSignIn}>
            Back to sign in
          </button>
        </form>
      ) : null}

      {step === 'enterOtp' ? (
        <form className="login-form" onSubmit={onVerifyOtp} noValidate>
          {success ? (
            <div className="login-alert is-success" role="status">
              <IconAlert />
              <span>{success}</span>
            </div>
          ) : null}
          {error ? (
            <div className="login-alert is-status" role="alert">
              <IconAlert />
              <span>{error}</span>
            </div>
          ) : null}

          <label className="login-field">
            6-digit code
            <span className="login-control">
              <span className="login-control-icon" aria-hidden="true">
                <IconLock />
              </span>
              <input
                className="login-otp-input"
                type="text"
                inputMode="numeric"
                autoComplete="one-time-code"
                pattern="\d{6}"
                maxLength={6}
                value={otp}
                onChange={(e) => setOtp(e.target.value.replace(/\D/g, '').slice(0, 6))}
                placeholder="000000"
                autoFocus
                required
              />
            </span>
          </label>

          <button className="login-submit" type="submit" disabled={submitting}>
            {submitting ? (
              <>
                <span className="login-spinner" aria-hidden="true" />
                Verifying…
              </>
            ) : (
              'Verify OTP'
            )}
          </button>
          <button
            type="button"
            className="login-forgot login-resend"
            onClick={() => void onSendOtp()}
            disabled={submitting}
          >
            Resend code
          </button>
          <button type="button" className="login-back" onClick={backToSignIn}>
            Back to sign in
          </button>
        </form>
      ) : null}

      {step === 'newPassword' ? (
        <form className="login-form" onSubmit={onResetPassword} noValidate>
          {error ? (
            <div className="login-alert is-status" role="alert">
              <IconAlert />
              <span>{error}</span>
            </div>
          ) : null}

          <label className="login-field">
            New password
            <span className="login-control">
              <span className="login-control-icon" aria-hidden="true">
                <IconLock />
              </span>
              <input
                type={showNewPassword ? 'text' : 'password'}
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                placeholder="At least 8 characters, letters and a number"
                autoComplete="new-password"
                minLength={8}
                autoFocus
                required
              />
              <button
                type="button"
                className="login-visibility"
                onClick={() => setShowNewPassword((v) => !v)}
                aria-label={showNewPassword ? 'Hide password' : 'Show password'}
              >
                {showNewPassword ? <IconEyeOff /> : <IconEye />}
              </button>
            </span>
          </label>

          <label className="login-field">
            Confirm password
            <span className="login-control">
              <span className="login-control-icon" aria-hidden="true">
                <IconLock />
              </span>
              <input
                type={showNewPassword ? 'text' : 'password'}
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                placeholder="Re-enter new password"
                autoComplete="new-password"
                minLength={8}
                required
              />
            </span>
          </label>

          <button className="login-submit" type="submit" disabled={submitting}>
            {submitting ? (
              <>
                <span className="login-spinner" aria-hidden="true" />
                Updating…
              </>
            ) : (
              'Set new password'
            )}
          </button>
          <button type="button" className="login-back" onClick={backToSignIn}>
            Back to sign in
          </button>
        </form>
      ) : null}
    </div>
  );
}
