
import type { DashboardData, PageId } from '../data/dashboardData';
import type { AuthUser } from '../services/auth';

interface SidebarProps {
  data: DashboardData['sidebar'];
  activePage: PageId;
  onNavigate: (page: PageId) => void;
  onLogout: () => void;
  user: AuthUser;
}

export function Sidebar({
  data,
  activePage,
  onNavigate,
  onLogout,
  user,
}: SidebarProps) {
  const userInitial = (
    user.full_name || user.email || 'U'
  ).charAt(0).toUpperCase();

  return (
    <aside className="sidebar" aria-label="Primary Navigation">
      <div className="sidebar-top">
        <div className="brand-block">
          <div className="brand-icon" aria-hidden="true" />

          <div className="brand-text-group">
            <span className="brand-title">{data.brandTitle}</span>
            <span className="brand-subtitle">{data.brandSubtitle}</span>
          </div>
        </div>

        <nav className="nav-section" aria-label={data.workspaceLabel}>
          <div className="sidebar-section-label">
            {data.workspaceLabel}
          </div>

          <ul className="nav-list">
            {data.navItems.map((item) => {
              const isActive = item.id === activePage;

              return (
                <li key={item.id}>
                  <button
                    type="button"
                    onClick={() => onNavigate(item.id)}
                    className={`nav-item nav-button ${
                      isActive
                        ? 'nav-item--active'
                        : 'nav-item--inactive'
                    }`}
                    aria-current={isActive ? 'page' : undefined}
                  >
                    <span
                      className={
                        isActive
                          ? 'nav-dot-filled'
                          : 'nav-dot-outline'
                      }
                      aria-hidden="true"
                    />

                    <span>{item.label}</span>
                  </button>
                </li>
              );
            })}
          </ul>
        </nav>
      </div>

      <div className="sidebar-bottom">
        <div className="sidebar-account">
          <div className="sidebar-account-avatar">
            {userInitial}
          </div>

          <div className="sidebar-account-info">
            <strong>{user.full_name || 'User'}</strong>
            <small>{user.email}</small>
          </div>
        </div>

        <div>
          <div
            className="sidebar-section-label"
            style={{
              padding: '0 2px',
              marginBottom: '7px',
            }}
          >
            {data.systemStatusLabel}
          </div>

          <div className="system-status-panel">
            <span
              className="system-status-dot"
              aria-hidden="true"
            />

            <span className="system-status-text">
              {data.systemStatusText}
            </span>
          </div>
        </div>

        <button
          type="button"
          className="sidebar-logout"
          onClick={onLogout}
        >
          <svg
            width="16"
            height="16"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.8"
            strokeLinecap="round"
            strokeLinejoin="round"
            aria-hidden="true"
          >
            <path d="M10 17l5-5-5-5" />
            <path d="M15 12H3" />
            <path d="M12 3h6a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-6" />
          </svg>

          Logout
        </button>

        <div className="sidebar-version">
          {data.versionText}
        </div>
      </div>
    </aside>
  );
}
