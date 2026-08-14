import BrandLogo from '../BrandLogo';
import FeatureMarquee from './FeatureMarquee';

const LIFECYCLE = ['Purchase', 'Assign', 'Repair', 'Return', 'Dispose'] as const;

export default function ProductHero() {
  return (
    <aside className="login-hero">
      <div className="login-hero-intro">
        <header className="login-branding">
          <BrandLogo size={60} from="#7BAAC9" to="#7BAAC9" />
          <div className="login-branding-copy">
            <strong>Asset Management System</strong>
            <span>IT Asset Operations</span>
          </div>
        </header>

        <div className="login-hero-copy">
          <h1>
            Manage every asset.
            <br />
            <span className="login-hero-accent">Know every detail.</span>
          </h1>
          <p>Track, assign, maintain, and retire every company asset from one system.</p>
          <p className="login-hero-pill">IT workspace · Admin access</p>
        </div>
      </div>

      <div className="login-hero-main">
        <FeatureMarquee />
      </div>

      <ol className="login-lifecycle" aria-label="Asset lifecycle">
        {LIFECYCLE.map((label) => (
          <li key={label}>
            <span className="login-lifecycle-dot" />
            {label}
          </li>
        ))}
      </ol>
    </aside>
  );
}
