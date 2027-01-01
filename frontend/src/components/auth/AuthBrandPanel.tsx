/** Left brand panel shared by the sign-in and sign-up pages. */
export function AuthBrandPanel() {
  return (
    <section className="login-brand">
      <div className="login-brand-top">
        <div className="login-logo-icon">
          <svg viewBox="0 0 40 40" fill="none" aria-hidden="true">
            <path d="M5 32V23H11V32H5Z" fill="#42A5FF" />
            <path d="M16 32V15H22V32H16Z" fill="#39C7FF" />
            <path d="M27 32V7H33V32H27Z" fill="#5BE8F5" />
            <path
              d="M5 18L14 12L21 16L34 5"
              stroke="white"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
            <circle cx="34" cy="5" r="2.3" fill="white" />
          </svg>
        </div>

        <div>
          <div className="login-brand-name">
            <span className="login-brand-venture">VENTURE</span>
            <span className="login-brand-x">X</span>
          </div>
          <div className="login-tagline">Intelligence Redefined</div>
        </div>
      </div>

      <div className="login-brand-divider" />

      <h1 className="login-hero-heading">
        Decisions, backed by <span>evidence.</span>
      </h1>

      <p className="login-hero-description">
        Transform complex business data into meaningful insights.
        Understand performance, discover opportunities and make
        smarter decisions with VentureX.
      </p>

      <div className="login-features">
        <div className="login-feature">
          <div className="login-feature-icon">◈</div>
          <span>Understand</span>
        </div>
        <div className="login-feature">
          <div className="login-feature-icon">⌁</div>
          <span>Discover</span>
        </div>
        <div className="login-feature">
          <div className="login-feature-icon">↗</div>
          <span>Decide</span>
        </div>
      </div>
    </section>
  );
}
