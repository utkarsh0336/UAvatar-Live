import { Brand } from "./Brand";
import { Icon } from "./Icon";

interface Props {
  onBack?: () => void;
  backLabel?: string;
  onSignOut?: () => void;
}

export function AppHeader({ onBack, backLabel = "Back", onSignOut }: Props) {
  return (
    <header className="uav-header">
      <div className="uav-container uav-header__inner">
        <div className="uav-header__left">
          {onBack && (
            <button type="button" className="uav-btn uav-btn--ghost uav-btn--icon-text" onClick={onBack} aria-label={`Back to ${backLabel.toLowerCase()}`}>
              <Icon name="arrowLeft" size={18} />
              <span className="uav-back-text">{backLabel}</span>
            </button>
          )}
          <Brand tone="light" />
        </div>
        <div className="uav-header__right">
          <span className="uav-badge uav-badge--on-dark" title="Sign-in and live calls are simulated in this preview">
            Preview
          </span>
          {onSignOut && (
            <button type="button" className="uav-btn uav-btn--ghost" onClick={onSignOut}>
              Leave preview
            </button>
          )}
        </div>
      </div>
    </header>
  );
}
