import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import {
  useListFeedback,
  getListFeedbackQueryKey,
  type FeedbackItem,
} from "@workspace/api-client-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  CardDescription,
} from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Lock, Inbox, RefreshCw, LogOut, Mail, AlertTriangle } from "lucide-react";

const TOKEN_KEY = "feedback_admin_token";

const CATEGORY_META: Record<
  string,
  { label: string; className: string }
> = {
  feature: { label: "Feature request", className: "bg-primary/15 text-primary border-primary/30" },
  model: { label: "Model request", className: "bg-blue-500/15 text-blue-400 border-blue-500/30" },
  bug: { label: "Bug report", className: "bg-red-500/15 text-red-400 border-red-500/30" },
  other: { label: "General", className: "bg-muted text-muted-foreground border-border" },
};

function AdminLogin({ onSubmit }: { onSubmit: (token: string) => void }) {
  const [value, setValue] = useState("");
  return (
    <div className="max-w-sm mx-auto mt-12 sm:mt-20">
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Lock className="w-5 h-5 text-primary" />
            Admin access
          </CardTitle>
          <CardDescription>
            Enter the admin password to view submitted feedback.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (value.trim()) onSubmit(value.trim());
            }}
            className="space-y-4"
          >
            <div className="space-y-2">
              <Label htmlFor="admin-token">Admin password</Label>
              <Input
                id="admin-token"
                type="password"
                value={value}
                onChange={(e) => setValue(e.target.value)}
                placeholder="••••••••"
                autoComplete="current-password"
                autoFocus
                className="bg-background"
              />
            </div>
            <Button type="submit" className="w-full" disabled={!value.trim()}>
              Unlock
            </Button>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}

function FeedbackRow({ item }: { item: FeedbackItem }) {
  const meta = CATEGORY_META[item.category] ?? CATEGORY_META.other;
  const date = item.created_at
    ? new Date(item.created_at).toLocaleString(undefined, {
        dateStyle: "medium",
        timeStyle: "short",
      })
    : "";
  return (
    <Card>
      <CardContent className="pt-5 space-y-3">
        <div className="flex flex-wrap items-center gap-3 justify-between">
          <Badge variant="outline" className={meta.className}>
            {meta.label}
          </Badge>
          <span className="text-xs text-muted-foreground font-mono">{date}</span>
        </div>
        <p className="text-sm whitespace-pre-wrap leading-relaxed">
          {item.message}
        </p>
        {item.email && (
          <a
            href={`mailto:${item.email}`}
            className="inline-flex items-center gap-1.5 text-xs text-primary hover:underline"
          >
            <Mail className="w-3.5 h-3.5" />
            {item.email}
          </a>
        )}
      </CardContent>
    </Card>
  );
}

function FeedbackInbox({
  token,
  onLogout,
}: {
  token: string;
  onLogout: () => void;
}) {
  const { data, isLoading, error, refetch, isFetching } = useListFeedback({
    query: { retry: false, gcTime: 0, queryKey: getListFeedbackQueryKey() },
    request: { headers: { "X-Admin-Token": token } },
  });

  if (isLoading) {
    return (
      <div className="space-y-4 max-w-3xl mx-auto">
        {Array.from({ length: 4 }).map((_, i) => (
          <Skeleton key={i} className="h-28" />
        ))}
      </div>
    );
  }

  if (error) {
    const status = (error as { status?: number })?.status;
    const msg =
      status === 401
        ? "That password is incorrect."
        : status === 503
          ? "Admin access isn't configured on the server yet. Set the FEEDBACK_ADMIN_TOKEN secret first."
          : "Couldn't load feedback. Please try again.";
    return (
      <div className="max-w-sm mx-auto mt-12 sm:mt-20">
        <Card>
          <CardContent className="pt-6 space-y-4 text-center">
            <AlertTriangle className="w-8 h-8 text-red-400 mx-auto" />
            <p className="text-sm text-muted-foreground">{msg}</p>
            <Button variant="outline" onClick={onLogout} className="w-full">
              Back
            </Button>
          </CardContent>
        </Card>
      </div>
    );
  }

  const items = data?.items ?? [];

  return (
    <div className="max-w-3xl mx-auto space-y-6">
      <div className="flex items-center justify-between gap-4">
        <div className="flex items-center gap-2">
          <Inbox className="w-6 h-6 text-primary" />
          <h1 className="text-2xl font-bold tracking-tight">Feedback inbox</h1>
          <Badge variant="secondary" className="ml-1">
            {data?.total ?? 0}
          </Badge>
        </div>
        <div className="flex items-center gap-2">
          <Button
            variant="outline"
            size="sm"
            onClick={() => refetch()}
            disabled={isFetching}
          >
            <RefreshCw
              className={`w-4 h-4 mr-2 ${isFetching ? "animate-spin" : ""}`}
            />
            Refresh
          </Button>
          <Button variant="ghost" size="sm" onClick={onLogout}>
            <LogOut className="w-4 h-4 mr-2" />
            Lock
          </Button>
        </div>
      </div>

      {items.length === 0 ? (
        <div className="text-sm text-muted-foreground border border-dashed rounded-lg py-16 text-center">
          No feedback yet. Submissions will appear here.
        </div>
      ) : (
        <div className="space-y-4">
          {items.map((item) => (
            <FeedbackRow key={item.id} item={item} />
          ))}
        </div>
      )}
    </div>
  );
}

export function AdminFeedback() {
  const queryClient = useQueryClient();
  const [token, setToken] = useState<string>(
    () => sessionStorage.getItem(TOKEN_KEY) ?? "",
  );

  const login = (t: string) => {
    sessionStorage.setItem(TOKEN_KEY, t);
    setToken(t);
  };

  const logout = () => {
    queryClient.removeQueries({ queryKey: getListFeedbackQueryKey() });
    sessionStorage.removeItem(TOKEN_KEY);
    setToken("");
  };

  if (!token) {
    return <AdminLogin onSubmit={login} />;
  }

  return <FeedbackInbox key={token} token={token} onLogout={logout} />;
}
