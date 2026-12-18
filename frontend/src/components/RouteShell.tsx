import type { ReactNode } from "react";

import Sidebar from "@/components/layout/Sidebar";
import Topbar from "@/components/layout/Topbar";

type Props = {
  children: ReactNode;
};

export default function RouteShell({ children }: Props) {
  return (
    <div className="route-shell">
      <Sidebar />

      <div className="route-shell-main">
        <Topbar />

        {children}
      </div>
    </div>
  );
}
