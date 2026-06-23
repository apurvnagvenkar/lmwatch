import { Switch, Route, Router as WouterRouter } from "wouter";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Toaster } from "@/components/ui/toaster";
import { TooltipProvider } from "@/components/ui/tooltip";
import { Layout } from "@/components/layout";
import { Home } from "@/pages/home";
import { Models } from "@/pages/models";
import { ModelProfile } from "@/pages/model-profile";
import { Compare } from "@/pages/compare";
import { Feedback } from "@/pages/feedback";
import { AdminFeedback } from "@/pages/admin-feedback";
import { AdminDiscoveries } from "@/pages/admin-discoveries";
import NotFound from "@/pages/not-found";

const queryClient = new QueryClient();

function Router() {
  return (
    <Layout>
      <Switch>
        <Route path="/" component={Home} />
        <Route path="/models" component={Models} />
        <Route path="/models/:id" component={ModelProfile} />
        <Route path="/compare" component={Compare} />
        <Route path="/feedback" component={Feedback} />
        <Route path="/admin/feedback" component={AdminFeedback} />
        <Route path="/admin/discoveries" component={AdminDiscoveries} />
        <Route component={NotFound} />
      </Switch>
    </Layout>
  );
}

function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <TooltipProvider>
        <WouterRouter base={import.meta.env.BASE_URL.replace(/\/$/, "")}>
          <Router />
        </WouterRouter>
        <Toaster />
      </TooltipProvider>
    </QueryClientProvider>
  );
}

export default App;
