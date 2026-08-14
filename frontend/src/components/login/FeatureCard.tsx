import type { LoginFeature } from './features';

export default function FeatureCard({
  feature,
  active = false,
}: {
  feature: LoginFeature;
  active?: boolean;
}) {
  const Icon = feature.icon;

  return (
    <article
      className={`login-feature-card${active ? ' is-active' : ''}`}
      data-tone={feature.tone}
    >
      <header className="login-feature-head">
        <span className="login-kicker">
          <Icon />
          {feature.kicker}
        </span>
      </header>
      <div className="login-feature-body">
        <h3>{feature.title}</h3>
        <p>{feature.description}</p>
      </div>
      <ul className="login-feature-tags">
        {feature.tags.map((tag) => (
          <li key={tag}>{tag}</li>
        ))}
      </ul>
    </article>
  );
}
