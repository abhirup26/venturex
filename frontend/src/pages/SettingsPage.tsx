import { Settings } from "lucide-react";

import { PlaceholderPage } from "@/components/common/PlaceholderPage";

export function SettingsPage() {
  return (
    <PlaceholderPage
      title="Settings"
      description="Workspace configuration, data-source checks and display preferences. Analysis reads directly from the FastAPI backend, so no workspace settings are required yet."
      icon={Settings}
      planned={[
        "Backend connection diagnostics and API base URL display",
        "Data import validation and quality reports",
        "Display preferences such as number and date formats",
        "Demo-data reset and export controls",
      ]}
    />
  );
}
