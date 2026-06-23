import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Link } from "wouter";
import {
  useListDiscoveries,
  getListDiscoveriesQueryKey,
  useRunDiscovery,
  useApproveDiscovery,
  useRejectDiscovery,
  ListDiscoveriesStatus,
  type PendingModel,
  type DiscoveryRunInfo,
  type ListDiscoveriesStatus as ListDiscoveriesStatusType,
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
import {
  Lock,
  Radar,
  RefreshCw,
  LogOut,
  AlertTriangle,
  Check,
  X,
  ExternalLink,
  Download,
  Heart,
  ArrowRight,
  Clock,
  CheckCircle2,
  XCircle,
} from "lucide-react";

const TOKEN_KEY = "feedback_admin_token";

const STATUS_TABS: { value: ListDiscoveriesStatusType; label: string }[] = [
  { value: ListDiscoveriesStatus.pending, label: "Pending" },
  { value: ListDiscoveriesStatus.approved, label: "Approved" },
  { value: ListDiscoveriesStatus.rejected, label: "Rejected" },
];

function fmtNum(n?: number | null): string {
  if (n == null) return "—";
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M`;
  if (n >= 1_000) return `${(n / 1_000).toFixed(1)}k`;
  return String(n);
}

function fmtParams(b?: number | null): string {
  if (b == null) return "—";
  if (b < 1) return `${Math.round(b * 1000)}M`;
  return `${b.toFixed(b < 10 ? 2 : 1)}B`;
}

function fmtDate(s?: string | null): string {
  if (!s) return "";
  return new Date(s).toLocaleString(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  });
}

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
            Enter the admin password to review discovered models.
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

function LastRunBanner({ run }: { run?: DiscoveryRunInfo | null }) {
  if (!run) {
    return (
      <div className="text-sm text-muted-foreground border border-dashed rounded-lg px-4 py-3">
        No discovery run yet. The job runs automatically every day at 06:00 UTC,
        or trigger one now.
      </div>
    );
  }
  const icon =
    run.status === "complete" ? (
      <CheckCircle2 className="w-4 h-4 text-primary" />
    ) : run.status === "failed" ? (
      <XCircle className="w-4 h-4 text-red-400" />
    ) : (
      <Clock className="w-4 h-4 text-amber-400 animate-pulse" />
    );
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-sm border rounded-lg px-4 py-3 bg-card">
      <span className="flex items-center gap-2 font-medium">
        {icon}
        Last run {run.status}
      </span>
      <span className="text-muted-foreground">
        {fmtDate(run.finished_at ?? run.started_at)}
      </span>
      <span className="text-muted-foreground">
        <span className="font-mono text-foreground">{run.discovered ?? 0}</span>{" "}
        staged ·{" "}
        <span className="font-mono text-foreground">{run.scanned ?? 0}</span>{" "}
        scanned
      </span>
      <Badge variant="outline" className="capitalize">
        {run.trigger}
      </Badge>
      {run.error && (
        <span className="text-red-400 text-xs w-full">{run.error}</span>
      )}
    </div>
  );
}

function PendingCard({
  item,
  token,
  onChanged,
}: {
  item: PendingModel;
  token: string;
  onChanged: () => void;
}) {
  const approve = useApproveDiscovery({
    mutation: { onSuccess: onChanged },
    request: { headers: { "X-Admin-Token": token } },
  });
  const reject = useRejectDiscovery({
    mutation: { onSuccess: onChanged },
    request: { headers: { "X-Admin-Token": token } },
  });
  const busy = approve.isPending || reject.isPending;
  const isPending = item.status === "pending";

  const formats: string[] = [];
  if (item.has_safetensors) formats.push("safetensors");
  if (item.has_gguf) formats.push("GGUF");

  return (
    <Card>
      <CardContent className="pt-5 space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <a
              href={`https://huggingface.co/${item.hf_model_id}`}
              target="_blank"
              rel="noopener noreferrer"
              className="font-semibold text-sm hover:text-primary inline-flex items-center gap-1.5 break-all"
            >
              {item.hf_model_id}
              <ExternalLink className="w-3.5 h-3.5 shrink-0 opacity-60" />
            </a>
            <div className="text-xs text-muted-foreground mt-0.5">
              {item.author ? `by ${item.author}` : "unknown author"}
              {item.created_at_hf && ` · uploaded ${fmtDate(item.created_at_hf)}`}
            </div>
          </div>
          <div className="flex items-center gap-1.5 shrink-0">
            {item.gated && (
              <Badge
                variant="outline"
                className="bg-amber-500/15 text-amber-400 border-amber-500/30"
              >
                gated
              </Badge>
            )}
            {item.architecture_type && (
              <Badge variant="secondary" className="capitalize">
                {item.architecture_type}
              </Badge>
            )}
          </div>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-sm">
          <Stat label="Params">
            {fmtParams(item.total_params_b)}
            {item.active_params_b != null &&
              item.active_params_b !== item.total_params_b && (
                <span className="text-muted-foreground text-xs">
                  {" "}
                  ({fmtParams(item.active_params_b)} active)
                </span>
              )}
          </Stat>
          <Stat label="Min memory (int4)">
            {item.memory_int4_gb != null
              ? `${item.memory_int4_gb.toFixed(2)} GB`
              : "—"}
          </Stat>
          <Stat label="Downloads">
            <span className="inline-flex items-center gap-1">
              <Download className="w-3 h-3 opacity-60" />
              {fmtNum(item.downloads)}
            </span>
          </Stat>
          <Stat label="Likes">
            <span className="inline-flex items-center gap-1">
              <Heart className="w-3 h-3 opacity-60" />
              {fmtNum(item.likes)}
            </span>
          </Stat>
        </div>

        {formats.length > 0 && (
          <div className="flex flex-wrap gap-1.5">
            {formats.map((f) => (
              <Badge key={f} variant="outline" className="text-xs font-mono">
                {f}
              </Badge>
            ))}
            {item.license && (
              <Badge variant="outline" className="text-xs">
                {item.license}
              </Badge>
            )}
          </div>
        )}

        {(approve.error || reject.error) && (
          <p className="text-xs text-red-400">
            {(approve.error || reject.error) &&
              "Action failed. Please try again."}
          </p>
        )}

        <div className="flex items-center gap-2 pt-1">
          {isPending ? (
            <>
              <Button
                size="sm"
                onClick={() => approve.mutate({ pendingId: item.id })}
                disabled={busy}
              >
                <Check className="w-4 h-4 mr-1.5" />
                Approve
              </Button>
              <Button
                size="sm"
                variant="outline"
                onClick={() => reject.mutate({ pendingId: item.id })}
                disabled={busy}
              >
                <X className="w-4 h-4 mr-1.5" />
                Reject
              </Button>
            </>
          ) : item.status === "approved" ? (
            <div className="flex items-center gap-3 w-full">
              <Badge
                variant="outline"
                className="bg-primary/15 text-primary border-primary/30"
              >
                Approved {item.reviewed_at && `· ${fmtDate(item.reviewed_at)}`}
              </Badge>
              {item.model_id && (
                <Link
                  href={`/models/${item.model_id}`}
                  className="text-xs text-primary hover:underline inline-flex items-center gap-1 ml-auto"
                >
                  View in catalog
                  <ArrowRight className="w-3.5 h-3.5" />
                </Link>
              )}
            </div>
          ) : (
            <Badge variant="outline" className="text-muted-foreground">
              Rejected {item.reviewed_at && `· ${fmtDate(item.reviewed_at)}`}
            </Badge>
          )}
        </div>
      </CardContent>
    </Card>
  );
}

function Stat({
  label,
  children,
}: {
  label: string;
  children: React.ReactNode;
}) {
  return (
    <div>
      <div className="text-xs text-muted-foreground">{label}</div>
      <div className="font-medium font-mono">{children}</div>
    </div>
  );
}

function DiscoveriesDashboard({
  token,
  onLogout,
}: {
  token: string;
  onLogout: () => void;
}) {
  const queryClient = useQueryClient();
  const [status, setStatus] = useState<ListDiscoveriesStatusType>(
    ListDiscoveriesStatus.pending,
  );

  const { data, isLoading, error, refetch, isFetching } = useListDiscoveries(
    { status },
    {
      query: {
        retry: false,
        gcTime: 0,
        queryKey: getListDiscoveriesQueryKey({ status }),
      },
      request: { headers: { "X-Admin-Token": token } },
    },
  );

  const invalidateAll = () =>
    queryClient.invalidateQueries({ queryKey: ["/api/discoveries"] });

  const run = useRunDiscovery({
    mutation: { onSuccess: () => setTimeout(invalidateAll, 1500) },
    request: { headers: { "X-Admin-Token": token } },
  });

  if (error) {
    const code = (error as { status?: number })?.status;
    const msg =
      code === 401
        ? "That password is incorrect."
        : code === 503
          ? "Admin access isn't configured on the server yet. Set the FEEDBACK_ADMIN_TOKEN secret first."
          : "Couldn't load discoveries. Please try again.";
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

  const counts = data?.counts;

  return (
    <div className="max-w-3xl mx-auto space-y-6">
      <div className="flex items-center justify-between gap-4">
        <div className="flex items-center gap-2">
          <Radar className="w-6 h-6 text-primary" />
          <h1 className="text-2xl font-bold tracking-tight">
            Discovery review
          </h1>
        </div>
        <div className="flex items-center gap-2">
          <Button
            size="sm"
            onClick={() => run.mutate({ params: {} })}
            disabled={run.isPending}
          >
            <Radar
              className={`w-4 h-4 mr-2 ${run.isPending ? "animate-spin" : ""}`}
            />
            {run.isPending ? "Running…" : "Run discovery now"}
          </Button>
          <Button
            variant="outline"
            size="sm"
            onClick={() => refetch()}
            disabled={isFetching}
          >
            <RefreshCw
              className={`w-4 h-4 ${isFetching ? "animate-spin" : ""}`}
            />
          </Button>
          <Button variant="ghost" size="sm" onClick={onLogout}>
            <LogOut className="w-4 h-4 mr-2" />
            Lock
          </Button>
        </div>
      </div>

      <LastRunBanner run={data?.last_run} />

      {run.isSuccess && (
        <div className="text-xs text-muted-foreground">
          Discovery started — new models will appear shortly. Refresh in a
          moment.
        </div>
      )}

      <div className="flex items-center gap-1 border-b">
        {STATUS_TABS.map((tab) => {
          const active = tab.value === status;
          const count =
            tab.value === ListDiscoveriesStatus.pending
              ? counts?.pending
              : tab.value === ListDiscoveriesStatus.approved
                ? counts?.approved
                : counts?.rejected;
          return (
            <button
              key={tab.value}
              onClick={() => setStatus(tab.value)}
              className={`px-4 py-2 text-sm font-medium border-b-2 -mb-px transition-colors ${
                active
                  ? "border-primary text-foreground"
                  : "border-transparent text-muted-foreground hover:text-foreground"
              }`}
            >
              {tab.label}
              {count != null && (
                <span className="ml-1.5 text-xs text-muted-foreground">
                  {count}
                </span>
              )}
            </button>
          );
        })}
      </div>

      {isLoading ? (
        <div className="space-y-4">
          {Array.from({ length: 3 }).map((_, i) => (
            <Skeleton key={i} className="h-44" />
          ))}
        </div>
      ) : (data?.items.length ?? 0) === 0 ? (
        <div className="text-sm text-muted-foreground border border-dashed rounded-lg py-16 text-center">
          {status === "pending"
            ? "No models awaiting review. Run discovery to find the latest uploads."
            : `No ${status} models yet.`}
        </div>
      ) : (
        <div className="space-y-4">
          {data?.items.map((item) => (
            <PendingCard
              key={item.id}
              item={item}
              token={token}
              onChanged={invalidateAll}
            />
          ))}
        </div>
      )}
    </div>
  );
}

export function AdminDiscoveries() {
  const queryClient = useQueryClient();
  const [token, setToken] = useState<string>(
    () => sessionStorage.getItem(TOKEN_KEY) ?? "",
  );

  const login = (t: string) => {
    sessionStorage.setItem(TOKEN_KEY, t);
    setToken(t);
  };

  const logout = () => {
    queryClient.removeQueries({ queryKey: ["/api/discoveries"] });
    sessionStorage.removeItem(TOKEN_KEY);
    setToken("");
  };

  if (!token) {
    return <AdminLogin onSubmit={login} />;
  }

  return <DiscoveriesDashboard key={token} token={token} onLogout={logout} />;
}
