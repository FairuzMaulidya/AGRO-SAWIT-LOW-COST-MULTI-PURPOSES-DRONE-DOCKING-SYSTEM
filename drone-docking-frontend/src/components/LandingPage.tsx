
import { useState } from 'react';

type LandingPageProps = {
  onLogin: () => void;
  onRegister: () => void;
};

type IconName =
  | 'logo'
  | 'network'
  | 'target'
  | 'battery'
  | 'leaf'
  | 'radio'
  | 'image'
  | 'arrow'
  | 'menu'
  | 'close'
  | 'check'
  | 'layers'
  | 'drone';

function Icon({
  name,
  size = 18,
}: {
  name: IconName;
  size?: number;
}) {
  const common = {
    width: size,
    height: size,
    viewBox: '0 0 24 24',
    fill: 'none',
    stroke: 'currentColor',
    strokeWidth: 1.8,
    strokeLinecap: 'round' as const,
    strokeLinejoin: 'round' as const,
    'aria-hidden': true as const,
  };

  switch (name) {
    case 'logo':
      return (
        <svg {...common}>
          <circle cx="12" cy="12" r="2.2" />
          <circle cx="5" cy="5" r="2" />
          <circle cx="19" cy="5" r="2" />
          <circle cx="5" cy="19" r="2" />
          <circle cx="19" cy="19" r="2" />
          <path d="m10.5 10.5-4-4m7 4 4-4m-7 7-4 4m7-4 4 4" />
        </svg>
      );

    case 'network':
      return (
        <svg {...common}>
          <circle cx="12" cy="12" r="2" />
          <circle cx="5" cy="6" r="2" />
          <circle cx="19" cy="6" r="2" />
          <circle cx="5" cy="18" r="2" />
          <circle cx="19" cy="18" r="2" />
          <path d="m10.5 10.5-4-3m7-1 4 0m-7 7-4 3m7-3 4 3" />
        </svg>
      );

    case 'target':
      return (
        <svg {...common}>
          <circle cx="12" cy="12" r="8" />
          <circle cx="12" cy="12" r="3" />
          <path d="M12 2v3m0 14v3M2 12h3m14 0h3" />
        </svg>
      );

    case 'battery':
      return (
        <svg {...common}>
          <rect x="3" y="7" width="17" height="10" rx="2" />
          <path d="M20 10h2v4h-2M12 9l-3 4h3l-1 3 4-5h-3z" />
        </svg>
      );

    case 'leaf':
      return (
        <svg {...common}>
          <path d="M20 4c-8 0-14 3-14 10a6 6 0 0 0 6 6c7 0 10-7 8-16Z" />
          <path d="M4 21c3-6 7-9 12-12" />
        </svg>
      );

    case 'radio':
      return (
        <svg {...common}>
          <path d="M12 18v3m-4-3a6 6 0 0 1 8 0m-11-3a10 10 0 0 1 14 0M2 11a15 15 0 0 1 20 0" />
          <circle cx="12" cy="20" r="1" />
        </svg>
      );

    case 'image':
      return (
        <svg {...common}>
          <rect x="3" y="3" width="18" height="18" rx="3" />
          <circle cx="8.5" cy="8.5" r="1.5" />
          <path d="m21 15-5-5L5 21" />
          <path d="m13 18 3-3 3 3" />
        </svg>
      );

    case 'arrow':
      return (
        <svg {...common}>
          <path d="M5 12h14m-6-6 6 6-6 6" />
        </svg>
      );

    case 'menu':
      return (
        <svg {...common}>
          <path d="M4 6h16M4 12h16M4 18h16" />
        </svg>
      );

    case 'close':
      return (
        <svg {...common}>
          <path d="m18 6-12 12M6 6l12 12" />
        </svg>
      );

    case 'check':
      return (
        <svg {...common}>
          <path d="m5 12 4 4L19 6" />
        </svg>
      );

    case 'layers':
      return (
        <svg {...common}>
          <path d="m12 3 9 5-9 5-9-5 9-5Z" />
          <path d="m3 12 9 5 9-5M3 16l9 5 9-5" />
        </svg>
      );

    case 'drone':
      return (
        <svg {...common}>
          <rect x="9" y="9" width="6" height="6" rx="2" />
          <path d="m9 10-4-3m10 3 4-3M9 14l-4 3m10-3 4 3" />
          <circle cx="4" cy="6" r="2" />
          <circle cx="20" cy="6" r="2" />
          <circle cx="4" cy="18" r="2" />
          <circle cx="20" cy="18" r="2" />
        </svg>
      );

    default:
      return null;
  }
}

const capabilities: {
  icon: IconName;
  title: string;
  description: string;
}[] = [
  {
    icon: 'network',
    title: 'Dock Searching & Station Identification',
    description:
      'Detects docking station flags and reads ArUco Markers to identify each station.',
  },
  {
    icon: 'target',
    title: 'Autonomous Precision Landing',
    description:
      'Uses ArUco Markers as position references to support accurate and automatic landing.',
  },
  {
    icon: 'battery',
    title: 'Wireless Charging',
    description:
      'Supports wireless drone charging after the docking process is completed.',
  },
  {
    icon: 'leaf',
    title: 'Environmental Monitoring & Intelligence',
    description:
      'Monitors temperature, humidity, and light intensity to support operational decisions.',
  },
  {
    icon: 'radio',
    title: 'Inter-Station Communication',
    description:
      'Exchanges station status and metadata between docking stations through LoRa.',
  },
  {
    icon: 'image',
    title: 'Oil Palm Inspection & AI Analysis',
    description:
      'Processes oil palm inspection images and presents AI-based analysis results for review.',
  },
];

export function LandingPage({
  onLogin,
  onRegister,
}: LandingPageProps) {
  const [menuOpen, setMenuOpen] = useState(false);

  const closeMenu = () => setMenuOpen(false);

  return (
    <div className="lp-page">
      <header className="lp-header">
        <div className="lp-header-inner">
          <a className="lp-brand" href="#" onClick={closeMenu}>
            <span className="lp-brand-mark">
              <Icon name="logo" size={23} />
            </span>

            <span className="lp-brand-copy">
              <strong>DOCKING SYSTEM</strong>
              <small>Drone Inspection Platform</small>
            </span>
          </a>

          <button
            type="button"
            className="lp-menu-toggle"
            aria-label="Toggle navigation"
            onClick={() => setMenuOpen((open) => !open)}
          >
            <Icon name={menuOpen ? 'close' : 'menu'} size={21} />
          </button>

          <nav className={`lp-nav ${menuOpen ? 'lp-nav--open' : ''}`}>
            <a href="#features" onClick={closeMenu}>
              Features
            </a>

            <a href="#features" onClick={closeMenu}>
              Architecture
            </a>

            <button
              type="button"
              className="lp-nav-link"
              onClick={() => {
                closeMenu();
                onLogin();
              }}
            >
              Dashboard
            </button>

            <div className="lp-nav-actions">
              <button
                type="button"
                className="lp-button lp-button--outline lp-button--nav"
                onClick={() => {
                  closeMenu();
                  onLogin();
                }}
              >
                Login
              </button>

              <button
                type="button"
                className="lp-button lp-button--primary lp-button--nav"
                onClick={() => {
                  closeMenu();
                  onRegister();
                }}
              >
                Register
              </button>
            </div>
          </nav>
        </div>
      </header>

      <main>
        <section className="lp-hero">
          <div className="lp-container lp-hero-grid">
            <div className="lp-hero-copy">
              <div className="lp-eyebrow">
                <span className="lp-eyebrow-icon">
                  <Icon name="leaf" size={14} />
                </span>
                DRONE INSPECTION SYSTEM
              </div>

              <h1>
                LOW-COST MULTI-PURPOSES
                <span>DRONE DOCKING SYSTEM</span>
              </h1>

              <h2>
                An Integrated Docking Platform for Scalable Drone Inspection
                Operations in Oil Palm Plantations.
              </h2>

              <p className="lp-hero-description">
                Supporting autonomous drone operations through automated dock
                searching, precision landing, wireless charging, environmental
                monitoring, inter-station communication, and AI-based oil palm
                inspection — integrated into one centralized monitoring platform.
              </p>

              <div className="lp-hero-actions">
                <button
                  type="button"
                  className="lp-button lp-button--primary lp-button--large"
                  onClick={onLogin}
                >
                  Login to Dashboard
                  <Icon name="arrow" size={17} />
                </button>

                <button
                  type="button"
                  className="lp-button lp-button--outline lp-button--large"
                  onClick={onRegister}
                >
                  Create Account
                </button>
              </div>

              <div className="lp-hero-note">
                <span className="lp-online-dot" />
                Designed for scalable and efficient drone inspection in oil
                palm plantations
              </div>
            </div>

            <div className="lp-hero-visual">
              <img
                className="lp-hero-image"
                src="/images/landing-hero-art.png"
                alt="Drone docking system in an oil palm plantation"
              />

              <div className="lp-visual-topline">
                <span className="lp-status-light" />
                INTEGRATED SYSTEM
              </div>

              <div className="lp-ai-preview">
                <div className="lp-ai-preview-heading">
                  <span className="lp-ai-icon">
                    <Icon name="image" size={17} />
                  </span>

                  <div>
                    <strong>Oil Palm Inspection</strong>
                    <small>AI Analysis Preview</small>
                  </div>
                </div>

                <div className="lp-ai-preview-body">
                  <img
                    src="/images/oil-palm-analysis.png"
                    alt="Oil palm inspection image analyzed by AI"
                  />

                  <div className="lp-ai-status-list">
                    <div className="lp-ai-status lp-ai-status--healthy">
                      <span>
                        <Icon name="check" size={11} />
                      </span>

                      <div>
                        <strong>Healthy</strong>
                        <small>Healthy condition</small>
                      </div>
                    </div>

                    <div className="lp-ai-status lp-ai-status--review">
                      <span>!</span>

                      <div>
                        <strong>Early Issue</strong>
                        <small>Needs review</small>
                      </div>
                    </div>

                    <div className="lp-ai-status lp-ai-status--alert">
                      <span>!</span>

                      <div>
                        <strong>Abnormal</strong>
                        <small>Needs attention</small>
                      </div>
                    </div>
                  </div>
                </div>

                <div className="lp-ai-preview-footnote">
                  Illustrative AI result categories
                </div>
              </div>

              <div className="lp-visual-caption">
                <span>
                  <Icon name="drone" size={12} />
                  Autonomous drone operation
                </span>

                <span>
                  <Icon name="layers" size={12} />
                  Multi-purpose docking
                </span>
              </div>
            </div>
          </div>
        </section>

        <section className="lp-features-section" id="features">
          <div className="lp-container">
            <div className="lp-section-heading">
              <span className="lp-section-kicker">KEY CAPABILITIES</span>

              <h2>
                End-to-end solution for autonomous drone inspection.
              </h2>

              <p>
                A low-cost, multi-purpose docking system that connects drone
                operations, station monitoring, and oil palm inspection in one
                platform.
              </p>
            </div>

            <div className="lp-capability-grid">
              {capabilities.map((capability) => (
                <article
                  className="lp-capability-card"
                  key={capability.title}
                >
                  <div className="lp-capability-icon">
                    <Icon name={capability.icon} size={22} />
                  </div>

                  <h3>{capability.title}</h3>

                  <p>{capability.description}</p>
                </article>
              ))}
            </div>
          </div>
        </section>
      </main>
    </div>
  );
}
