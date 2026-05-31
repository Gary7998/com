import TopStatusBar from "./TopStatusBar";
import Sidebar from "./Sidebar";

interface Props {
  children: React.ReactNode;
}

export default function AppShell({ children }: Props) {
  return (
    <div className="h-full flex flex-col">
      <TopStatusBar />
      <div className="flex-1 flex min-h-0">
        <Sidebar />
        <main className="flex-1 flex min-w-0">{children}</main>
      </div>
    </div>
  );
}
