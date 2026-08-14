import BrandLogo from '../BrandLogo';
import FeatureMarquee from './FeatureMarquee';

export default function ProductHero() {
  return (
    <aside className="login-hero">
      <div className="login-hero-intro">
        <header className="login-branding">
          <BrandLogo size={56} />
          <div className="login-branding-copy">
            <strong>Asset Management System</strong>
            <span>IT Asset Operations</span>
          </div>
        </header>

        <div className="login-hero-copy">
          <h1>
            Manage every asset.
            <br />
            Know every detail.
          </h1>
          <p>
            Track, assign, maintain, repair, and retire every company asset from one centralized
            system.
          </p>
        </div>
      </div>

      <div className="login-hero-main">
        <FeatureMarquee />
      </div>

      <p className="login-hero-meta">Purchase · Assign · Repair · Return · Dispose</p>
    </aside>
  );
}
