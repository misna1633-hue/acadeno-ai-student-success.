import { PageHead } from "../components/ent";
import { Panel } from "../components/ui";
import { PasswordForm } from "./Account";

export default function SettingsPage() {
  return (
    <>
      <PageHead title="Settings" />
      <div className="settings-center">
        <Panel title="Change Password">
          <PasswordForm />
        </Panel>
      </div>
    </>
  );
}
