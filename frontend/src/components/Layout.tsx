import { Outlet, useLocation } from 'react-router-dom'
import HomeSidebar from './HomeSidebar'
import TopNavbar from './TopNavbar'

export default function Layout() {
  const registry = useLocation().pathname === '/agents'
  return (
    <div className={"flex h-screen flex-col "+(registry?"registry-shell":"")} style={{ background: 'var(--background)' }}>
      <TopNavbar />

      <div className="flex min-h-0 flex-1">
        <HomeSidebar />

        {/* Dashboard content */}
        <main className="workspace-main min-w-0 flex-1 overflow-y-auto">
          <div className="workspace-content mx-auto max-w-[1440px] px-4 py-7 sm:px-6 lg:px-8">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  )
}
