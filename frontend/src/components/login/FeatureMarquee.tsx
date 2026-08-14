import { useEffect, useRef, useState, type CSSProperties, type TransitionEvent } from 'react';
import FeatureCard from './FeatureCard';
import { LOGIN_FEATURES } from './features';

const COUNT = LOGIN_FEATURES.length;
const SLIDES = [...LOGIN_FEATURES, LOGIN_FEATURES[0]];
const INTERVAL_MS = 4000;

export default function FeatureMarquee({
  onIndexChange,
}: {
  onIndexChange?: (index: number) => void;
}) {
  const [index, setIndex] = useState(0);
  const [animate, setAnimate] = useState(true);
  const paused = useRef(false);

  const active = index % COUNT;

  useEffect(() => {
    onIndexChange?.(active);
  }, [active, onIndexChange]);

  useEffect(() => {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return undefined;

    const id = window.setInterval(() => {
      if (paused.current) return;
      setAnimate(true);
      setIndex((current) => current + 1);
    }, INTERVAL_MS);

    return () => window.clearInterval(id);
  }, []);

  function onTransitionEnd(event: TransitionEvent<HTMLDivElement>) {
    if (event.target !== event.currentTarget) return;
    if (index < COUNT) return;
    setAnimate(false);
    setIndex(0);
  }

  function goTo(next: number) {
    setAnimate(true);
    setIndex(next);
  }

  return (
    <div
      className="login-carousel"
      role="region"
      aria-roledescription="carousel"
      aria-label="Platform capabilities"
      onMouseEnter={() => {
        paused.current = true;
      }}
      onMouseLeave={() => {
        paused.current = false;
      }}
    >
      <div className="login-carousel-viewport">
        <div
          className={`login-carousel-track${animate ? '' : ' is-instant'}`}
          style={{ '--carousel-index': index } as CSSProperties}
          onTransitionEnd={onTransitionEnd}
        >
          {SLIDES.map((feature, i) => (
            <div className="login-carousel-slide" key={`${feature.id}-${i}`}>
              <FeatureCard feature={feature} active={i === index} />
            </div>
          ))}
        </div>
      </div>

      <div className="login-carousel-dots" role="tablist" aria-label="Feature slides">
        {LOGIN_FEATURES.map((feature, i) => (
          <button
            key={feature.id}
            type="button"
            role="tab"
            className={i === active ? 'is-active' : ''}
            aria-label={feature.title}
            aria-selected={i === active}
            onClick={() => goTo(i)}
          />
        ))}
      </div>
    </div>
  );
}
