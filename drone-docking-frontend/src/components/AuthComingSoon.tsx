import { useState, type FormEvent } from 'react';
import {
  loginAccount,
  registerAccount,
  saveAuthToken,
} from '../services/auth';

type AuthComingSoonProps = {
  page: 'login' | 'register';
  onBack: () => void;
  onPreviewDashboard: () => void;
};

function BrandMark() {
  return (
    <span className="lp-brand-mark">
      <svg
        width="22"
        height="22"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.8"
        strokeLinecap="round"
        strokeLinejoin="round"
        aria-hidden="true"
      >
        <rect x="9" y="9" width="6" height="6" rx="2" />
        <path d="m9 10-4-3m10 3 4-3M9 14l-4 3m10-3 4 3" />
        <circle cx="4" cy="6" r="2" />
        <circle cx="20" cy="6" r="2" />
        <circle cx="4" cy="18" r="2" />
        <circle cx="20" cy="18" r="2" />
      </svg>
    </span>
  );
}

export function AuthComingSoon({
  page,
  onBack,
  onPreviewDashboard,
}: AuthComingSoonProps) {
  const isLogin = page === 'login';

  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [formMessage, setFormMessage] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);

  const handleRegisterSubmit = async (
    event: FormEvent<HTMLFormElement>,
  ) => {
    event.preventDefault();
    setFormMessage('');

    if (password.length < 8) {
      setFormMessage('Password must contain at least 8 characters.');
      return;
    }

    if (password !== confirmPassword) {
      setFormMessage('Password and confirmation password do not match.');
      return;
    }

    setIsSubmitting(true);

    try {
      const response = await registerAccount({
        full_name: fullName.trim(),
        email: email.trim().toLowerCase(),
        password,
        password_confirm: confirmPassword,
      });

      saveAuthToken(response.token);
      onPreviewDashboard();
    } catch (error) {
      setFormMessage(
        error instanceof Error
          ? error.message
          : 'Registration failed. Please try again.',
      );
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleLoginSubmit = async (
    event: FormEvent<HTMLFormElement>,
  ) => {
    event.preventDefault();
    setFormMessage('');
    setIsSubmitting(true);

    try {
      const response = await loginAccount({
        email: email.trim().toLowerCase(),
        password,
      });

      saveAuthToken(response.token);
      onPreviewDashboard();
    } catch (error) {
      setFormMessage(
        error instanceof Error
          ? error.message
          : 'Login failed. Please try again.',
      );
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <main className="lp-auth-screen">
      <section className="lp-auth-card lp-register-card">
        <a
          className="lp-brand"
          href="#top"
          onClick={(event) => {
            event.preventDefault();
            onBack();
          }}
        >
          <BrandMark />

          <span className="lp-brand-copy">
            <strong>DOCKING SYSTEM</strong>
            <small>Drone Inspection Platform</small>
          </span>
        </a>

        <div className="lp-register-heading">
          <span className="lp-section-kicker">
            DRONE INSPECTION PLATFORM
          </span>

          <h1>{isLogin ? 'Welcome back' : 'Create your account'}</h1>

          <p>
            {isLogin
              ? 'Sign in to access the Drone Docking System monitoring platform.'
              : 'Register to access the Drone Docking System monitoring platform.'}
          </p>
        </div>

        {isLogin ? (
          <form className="lp-register-form" onSubmit={handleLoginSubmit}>
            <label className="lp-register-field">
              <span>Email Address</span>

              <input
                className="lp-register-input"
                type="email"
                name="email"
                placeholder="name@example.com"
                autoComplete="email"
                value={email}
                onChange={(event) => {
                  setEmail(event.target.value);
                  setFormMessage('');
                }}
                required
              />
            </label>

            <label className="lp-register-field">
              <span>Password</span>

              <div className="lp-register-password-wrap">
                <input
                  className="lp-register-input"
                  type={showPassword ? 'text' : 'password'}
                  name="password"
                  placeholder="Enter your password"
                  autoComplete="current-password"
                  value={password}
                  onChange={(event) => {
                    setPassword(event.target.value);
                    setFormMessage('');
                  }}
                  required
                />

                <button
                  className="lp-register-password-toggle"
                  type="button"
                  onClick={() => setShowPassword((visible) => !visible)}
                >
                  {showPassword ? 'Hide' : 'Show'}
                </button>
              </div>
            </label>

            {formMessage && (
              <div
                className="lp-register-message lp-register-message--error"
                role="alert"
              >
                {formMessage}
              </div>
            )}

            <button
              className="lp-button lp-button--primary lp-register-submit"
              type="submit"
              disabled={isSubmitting}
            >
              {isSubmitting ? 'Signing In...' : 'Sign In'}
              {!isSubmitting && <span>→</span>}
            </button>
          </form>
        ) : (
          <form className="lp-register-form" onSubmit={handleRegisterSubmit}>
            <label className="lp-register-field">
              <span>Full Name</span>

              <input
                className="lp-register-input"
                type="text"
                name="fullName"
                placeholder="Enter your full name"
                autoComplete="name"
                value={fullName}
                onChange={(event) => {
                  setFullName(event.target.value);
                  setFormMessage('');
                }}
                required
              />
            </label>

            <label className="lp-register-field">
              <span>Email Address</span>

              <input
                className="lp-register-input"
                type="email"
                name="email"
                placeholder="name@example.com"
                autoComplete="email"
                value={email}
                onChange={(event) => {
                  setEmail(event.target.value);
                  setFormMessage('');
                }}
                required
              />
            </label>

            <label className="lp-register-field">
              <span>Password</span>

              <div className="lp-register-password-wrap">
                <input
                  className="lp-register-input"
                  type={showPassword ? 'text' : 'password'}
                  name="password"
                  placeholder="Create a password"
                  autoComplete="new-password"
                  minLength={8}
                  value={password}
                  onChange={(event) => {
                    setPassword(event.target.value);
                    setFormMessage('');
                  }}
                  required
                />

                <button
                  className="lp-register-password-toggle"
                  type="button"
                  onClick={() => setShowPassword((visible) => !visible)}
                >
                  {showPassword ? 'Hide' : 'Show'}
                </button>
              </div>

              <small className="lp-register-hint">
                Use at least 8 characters.
              </small>
            </label>

            <label className="lp-register-field">
              <span>Confirm Password</span>

              <input
                className="lp-register-input"
                type={showPassword ? 'text' : 'password'}
                name="confirmPassword"
                placeholder="Re-enter your password"
                autoComplete="new-password"
                minLength={8}
                value={confirmPassword}
                onChange={(event) => {
                  setConfirmPassword(event.target.value);
                  setFormMessage('');
                }}
                required
              />
            </label>

            {formMessage && (
              <div
                className="lp-register-message lp-register-message--error"
                role="alert"
              >
                {formMessage}
              </div>
            )}

            <button
              className="lp-button lp-button--primary lp-register-submit"
              type="submit"
              disabled={isSubmitting}
            >
              {isSubmitting ? 'Creating Account...' : 'Create Account'}
              {!isSubmitting && <span>→</span>}
            </button>
          </form>
        )}

        <button
          className="lp-register-back"
          type="button"
          onClick={onBack}
        >
          Back to Landing Page
        </button>
      </section>
    </main>
  );
}
