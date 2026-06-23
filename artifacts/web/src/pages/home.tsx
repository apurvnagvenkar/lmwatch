import { Link } from "wouter";
import {
  useListTrendingModels,
  useListEdgePicks,
  useGetStats,
  useListMajorLabModels,
  type ModelSummary,
} from "@workspace/api-client-react";
import { FitCalculator } from "@/components/fit-calculator";
import { ModelCard } from "@/components/model-card";
import { IngestForm } from "@/components/ingest-form";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Building2, BarChart, Zap, ArrowRight, Activity, Database } from "lucide-react";

function ModelGrid({ models, loading, count = 4 }: { models?: ModelSummary[]; loading: boolean; count?: number }) {
  if (loading) {
    return (
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        {Array.from({ length: count }).map((_, i) => (
          <Skeleton key={i} className="h-48" />
        ))}
      </div>
    );
  }
  if (!models || models.length === 0) {
    return (
      <div className="text-sm text-muted-foreground border border-dashed rounded-lg py-10 text-center">
        Nothing to show yet.
      </div>
    );
  }
  return (
    <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
      {models.map((m) => (
        <ModelCard key={m.id} model={m} />
      ))}
    </div>
  );
}

function Stat({ label, value, primary }: { label: string; value?: number; primary?: boolean }) {
  return (
    <div className="p-4 rounded-md bg-secondary/40 border flex flex-col items-center justify-center text-center">
      <span className={`text-2xl font-bold ${primary ? "text-primary" : ""}`}>{value ?? 0}</span>
      <span className="text-xs text-muted-foreground font-mono mt-1">{label}</span>
    </div>
  );
}

export function Home() {
  const { data: stats } = useGetStats();
  const { data: majorLabs, isLoading: majorLabsLoading } = useListMajorLabModels({
    limit: 8,
  });
  const { data: edgePicks, isLoading: edgeLoading } = useListEdgePicks({ limit: 4 });
  const { data: trending, isLoading: trendingLoading } = useListTrendingModels({ limit: 8 });

  return (
    <div className="space-y-12 pb-16">
      {/* Hero */}
      <section className="pt-8 md:pt-14 pb-8 border-b">
        <div className="max-w-3xl">
          <div className="inline-flex items-center gap-2 text-xs font-mono text-primary border border-primary/30 rounded-full px-3 py-1 mb-5 bg-primary/5">
            <span className="w-1.5 h-1.5 rounded-full bg-primary animate-pulse" />
            SMALL LANGUAGE MODELS · EDGE &amp; ON-DEVICE
          </div>
          <h1 className="text-4xl md:text-5xl font-bold tracking-tighter mb-4">
            The database for <span className="text-primary">small language models</span>.
          </h1>
          <p className="text-xl text-muted-foreground font-light mb-8">
            Discover the latest SLMs, compare their specs, and find out exactly what hardware you
            need to run them locally.
          </p>
          <div className="flex flex-wrap gap-4">
            <Link
              href="/models"
              className="bg-primary text-primary-foreground px-6 py-3 rounded-md font-bold hover:bg-primary/90 transition-colors inline-flex items-center gap-2"
            >
              Browse Models <ArrowRight className="w-4 h-4" />
            </Link>
            <Link
              href="/compare"
              className="bg-secondary text-secondary-foreground px-6 py-3 rounded-md font-bold hover:bg-secondary/80 transition-colors border"
            >
              Compare Specs
            </Link>
          </div>
        </div>

        {stats && (
          <div className="grid grid-cols-3 max-w-md gap-4 mt-10">
            <Stat label="MODELS" value={stats.total_models} primary />
            <Stat label="DENSE" value={stats.dense_models} />
            <Stat label="MoE" value={stats.moe_models} />
          </div>
        )}
      </section>

      {/* From the major labs — flagship models from the big AI vendors */}
      <section className="space-y-6">
        <div className="flex items-end justify-between gap-4">
          <div>
            <h2 className="text-xl font-mono font-semibold flex items-center gap-2">
              <Building2 className="w-5 h-5 text-primary" />
              FROM THE MAJOR LABS
            </h2>
            <p className="text-sm text-muted-foreground mt-1">
              Flagship releases from Qwen, Google, Meta, DeepSeek, Microsoft and more.
            </p>
          </div>
          <Link
            href="/models?major_labs=true&sort=created_at&sort_dir=desc"
            className="text-sm text-primary hover:underline flex items-center gap-1 shrink-0"
          >
            See all <ArrowRight className="w-3 h-3" />
          </Link>
        </div>
        <ModelGrid models={majorLabs} loading={majorLabsLoading} count={8} />
      </section>

      {/* Hardware Fit Calculator — kept, but introduced */}
      <section>
        <Card className="border-primary/20 shadow-[0_0_25px_rgba(0,240,255,0.06)] bg-card/50 backdrop-blur overflow-hidden">
          <div className="border-b bg-secondary/20 p-5">
            <h2 className="text-lg font-mono font-semibold flex items-center gap-2 text-primary">
              <Zap className="w-5 h-5" />
              WILL IT FIT YOUR HARDWARE?
            </h2>
            <p className="text-sm text-muted-foreground mt-1">
              Pick a model and a device — Jetson, Raspberry Pi, a phone, or a laptop — and see
              instantly whether it runs, in any quantization.
            </p>
          </div>
          <CardContent className="p-6">
            <FitCalculator />
          </CardContent>
        </Card>
      </section>

      {/* Edge Picks */}
      <section className="space-y-6">
        <div className="flex items-center justify-between">
          <h2 className="text-xl font-mono font-semibold flex items-center gap-2">
            <Activity className="w-5 h-5 text-primary" />
            EDGE PICKS
          </h2>
          <Link
            href="/models?edge=true"
            className="text-sm text-primary hover:underline flex items-center gap-1"
          >
            See all <ArrowRight className="w-3 h-3" />
          </Link>
        </div>
        <ModelGrid models={edgePicks} loading={edgeLoading} />
      </section>

      {/* Trending */}
      <section className="space-y-6">
        <div className="flex items-center justify-between">
          <h2 className="text-xl font-mono font-semibold flex items-center gap-2">
            <BarChart className="w-5 h-5 text-primary" />
            TRENDING
          </h2>
          <Link
            href="/models?sort=created_at&sort_dir=desc"
            className="text-sm text-primary hover:underline flex items-center gap-1"
          >
            See all <ArrowRight className="w-3 h-3" />
          </Link>
        </div>
        <ModelGrid models={trending} loading={trendingLoading} count={8} />
      </section>

      {/* Add a model — moved here, de-emphasized */}
      <section>
        <Card className="bg-card/40 backdrop-blur">
          <CardContent className="p-6 md:flex md:items-center md:justify-between gap-8">
            <div className="mb-4 md:mb-0 md:max-w-md">
              <h2 className="text-lg font-mono font-semibold flex items-center gap-2">
                <Database className="w-5 h-5 text-primary" />
                ADD A MODEL
              </h2>
              <p className="text-sm text-muted-foreground mt-1">
                Missing a model? Paste a HuggingFace ID to analyze its architecture, memory needs,
                and edge-fit — then we enrich it with AI insights.
              </p>
            </div>
            <div className="md:flex-1 md:max-w-md w-full">
              <IngestForm />
            </div>
          </CardContent>
        </Card>
      </section>
    </div>
  );
}
