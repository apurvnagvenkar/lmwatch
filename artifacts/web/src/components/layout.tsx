import { Link, useLocation } from "wouter";
import { Box, Cpu, HardDrive, Search, MessageSquarePlus } from "lucide-react";

export function Layout({ children }: { children: React.ReactNode }) {
  const [location] = useLocation();

  const navItems = [
    { href: "/", label: "Overview", icon: HardDrive },
    { href: "/models", label: "Browse", icon: Search },
    { href: "/compare", label: "Compare", icon: Cpu },
    { href: "/feedback", label: "Feedback", icon: MessageSquarePlus },
  ];

  return (
    <div className="min-h-[100dvh] flex flex-col w-full dark">
      <header className="sticky top-0 z-50 w-full border-b bg-background/95 backdrop-blur supports-[backdrop-filter]:bg-background/60">
        <div className="container mx-auto flex h-16 items-center px-4">
          <Link href="/" className="flex items-center gap-2 mr-8 group">
            <div className="w-8 h-8 bg-primary text-primary-foreground flex items-center justify-center rounded-sm font-bold shadow-[0_0_15px_rgba(0,240,255,0.4)] group-hover:shadow-[0_0_25px_rgba(0,240,255,0.6)] transition-all">
              <Box className="w-5 h-5" />
            </div>
            <span className="font-bold tracking-tight text-lg uppercase hidden sm:inline-block">
              LM Watch: LMs To look out for
            </span>
          </Link>

          <nav className="flex items-center gap-1 md:gap-6 flex-1">
            {navItems.map((item) => (
              <Link
                key={item.href}
                href={item.href}
                className={`flex items-center gap-2 text-sm font-medium transition-colors px-3 py-2 rounded-md hover:bg-secondary ${
                  location === item.href
                    ? "text-primary bg-secondary/50"
                    : "text-muted-foreground hover:text-foreground"
                }`}
              >
                <item.icon className="w-4 h-4" />
                <span className="hidden sm:inline-block">{item.label}</span>
              </Link>
            ))}
          </nav>
        </div>
      </header>

      <main className="flex-1 container mx-auto px-4 py-8">
        {children}
      </main>

      <footer className="border-t py-8 text-center text-sm text-muted-foreground">
        <div className="container mx-auto px-4">
          <p className="font-mono text-xs">
            LMS_TO_LOOK_OUT_FOR v1.0.0 // EDGE DEPLOYMENT DISCOVERY
          </p>
        </div>
      </footer>
    </div>
  );
}
