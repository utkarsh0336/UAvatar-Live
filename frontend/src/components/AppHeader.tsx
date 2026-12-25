import { Brand } from "./Brand";
import { Icon } from "./Icon";

interface Props {
  onBack?: () => void;
  backLabel?: string;
}

export function AppHeader({ onBack, backLabel = "Back" }: Props) {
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
          <Brand tone="dark" />
        </div>
      </div>
    </header>
  );
}
