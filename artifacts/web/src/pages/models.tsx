import { useState, useEffect } from "react";
import { Link, useSearch } from "wouter";
import { useListModels, type ListModelsSort, type ListModelsSortDir } from "@workspace/api-client-react";
import { ModelCard } from "@/components/model-card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import { Slider } from "@/components/ui/slider";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Search, Filter, SlidersHorizontal } from "lucide-react";

const VALID_SORTS = ["downloads", "likes", "created_at", "last_modified", "total_params", "memory_fp16"];

export function Models() {
  const searchString = useSearch();

  const [search, setSearch] = useState("");
  const [archType, setArchType] = useState<string>("all");
  const [maxMemory, setMaxMemory] = useState<number[]>([64]);
  const [sort, setSort] = useState<ListModelsSort>("created_at");
  const [sortDir, setSortDir] = useState<ListModelsSortDir>("desc");
  const [majorLabs, setMajorLabs] = useState(false);
  const [edge, setEdge] = useState(false);
  const [limit, setLimit] = useState(24);

  // Reset the visible count whenever the query changes, so a new filter/sort
  // starts from the top instead of keeping a large page from a previous query.
  useEffect(() => {
    setLimit(24);
  }, [search, archType, maxMemory, majorLabs, edge, sort, sortDir]);

  // Apply incoming URL query params (e.g. from homepage "See all" links)
  useEffect(() => {
    const p = new URLSearchParams(searchString);
    const urlSort = p.get("sort");
    if (urlSort && VALID_SORTS.includes(urlSort)) setSort(urlSort as ListModelsSort);
    const urlDir = p.get("sort_dir");
    if (urlDir === "asc" || urlDir === "desc") setSortDir(urlDir);
    const urlFits = p.get("fits_gb");
    if (urlFits) {
      const n = Number(urlFits);
      if (!Number.isNaN(n)) setMaxMemory([Math.min(64, Math.max(4, n))]);
    }
    const urlArch = p.get("architecture_type");
    if (urlArch === "dense" || urlArch === "moe") setArchType(urlArch);
    const urlQ = p.get("q");
    if (urlQ) setSearch(urlQ);
    setMajorLabs(p.get("major_labs") === "true");
    setEdge(p.get("edge") === "true");
  }, [searchString]);

  const { data, isLoading } = useListModels({
    q: search || undefined,
    architecture_type: archType !== "all" ? archType as any : undefined,
    fits_gb: maxMemory[0] < 64 ? maxMemory[0] : undefined,
    major_labs: majorLabs || undefined,
    edge: edge || undefined,
    sort,
    sort_dir: sortDir,
    limit,
  });

  const shown = data?.items?.length ?? 0;
  const total = data?.total ?? 0;
  const hasMore = shown < total;

  return (
    <div className="space-y-6">
      <div className="flex flex-col md:flex-row justify-between items-start md:items-center gap-4 border-b pb-6">
        <div>
          <h1 className="text-3xl font-bold tracking-tight">Browse Models</h1>
          <p className="text-muted-foreground mt-1">Find the perfect model for your hardware.</p>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-4 gap-8">
        {/* Filters Sidebar */}
        <div className="space-y-8 bg-card/30 p-6 rounded-lg border">
          <div className="flex items-center gap-2 font-mono font-semibold mb-4 border-b pb-2">
            <SlidersHorizontal className="w-4 h-4 text-primary" />
            FILTERS
          </div>

          <div className="space-y-3">
            <Label htmlFor="search">Search</Label>
            <div className="relative">
              <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
              <Input
                id="search"
                placeholder="Model name, author..."
                className="pl-9"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
            </div>
          </div>

          <div className="flex items-center justify-between gap-2">
            <Label htmlFor="major-labs">Major labs only</Label>
            <Switch id="major-labs" checked={majorLabs} onCheckedChange={setMajorLabs} />
          </div>

          <div className="flex items-center justify-between gap-2">
            <Label htmlFor="edge-only">Edge devices only</Label>
            <Switch id="edge-only" checked={edge} onCheckedChange={setEdge} />
          </div>

          <div className="space-y-3">
            <Label>Architecture Type</Label>
            <Select value={archType} onValueChange={setArchType}>
              <SelectTrigger>
                <SelectValue placeholder="All" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All Architectures</SelectItem>
                <SelectItem value="dense">Dense Only</SelectItem>
                <SelectItem value="moe">Mixture of Experts (MoE)</SelectItem>
              </SelectContent>
            </Select>
          </div>

          <div className="space-y-4">
            <div className="flex justify-between items-center">
              <Label>Max Memory Target</Label>
              <span className="text-xs font-mono text-primary bg-primary/10 px-2 py-0.5 rounded">
                {maxMemory[0] >= 64 ? "Any" : `<= ${maxMemory[0]} GB`}
              </span>
            </div>
            <Slider
              defaultValue={[64]}
              max={64}
              step={4}
              value={maxMemory}
              onValueChange={setMaxMemory}
              className="py-4"
            />
            <div className="flex justify-between text-xs text-muted-foreground">
              <span>4GB</span>
              <span>64GB+</span>
            </div>
          </div>
          
          <Button variant="outline" className="w-full" onClick={() => {
            setSearch("");
            setArchType("all");
            setMaxMemory([64]);
            setMajorLabs(false);
            setEdge(false);
          }}>
            Reset Filters
          </Button>
        </div>

        {/* Results Grid */}
        <div className="lg:col-span-3 space-y-4">
          <div className="flex justify-between items-center bg-secondary/30 px-4 py-2 rounded border gap-4">
            <div className="text-sm font-mono text-muted-foreground">
              {isLoading ? "LOADING..." : `FOUND ${data?.total || 0} MODELS`}
            </div>
            <div className="flex items-center gap-2">
              <span className="text-xs font-mono text-muted-foreground hidden sm:inline">SORT</span>
              <Select value={sort} onValueChange={(v) => setSort(v as ListModelsSort)}>
                <SelectTrigger className="h-8 w-[170px] text-xs">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="downloads">Most downloads</SelectItem>
                  <SelectItem value="likes">Most likes</SelectItem>
                  <SelectItem value="created_at">Newest</SelectItem>
                  <SelectItem value="last_modified">Recently updated</SelectItem>
                  <SelectItem value="total_params">Params (largest)</SelectItem>
                  <SelectItem value="memory_fp16">Memory (largest)</SelectItem>
                </SelectContent>
              </Select>
            </div>
          </div>

          {isLoading ? (
            <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
              {[1, 2, 3, 4, 5, 6].map((i) => (
                <Skeleton key={i} className="h-56" />
              ))}
            </div>
          ) : data?.items && data.items.length > 0 ? (
            <>
              <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
                {data.items.map((model) => (
                  <ModelCard key={model.id} model={model} />
                ))}
              </div>
              {hasMore && (
                <div className="flex flex-col items-center gap-2 pt-6">
                  <Button variant="outline" onClick={() => setLimit((l) => l + 24)}>
                    Load more models
                  </Button>
                  <span className="text-xs font-mono text-muted-foreground">
                    SHOWING {shown} OF {total}
                  </span>
                </div>
              )}
            </>
          ) : (
            <div className="text-center py-24 bg-card/30 rounded-lg border border-dashed">
              <Filter className="w-12 h-12 text-muted-foreground mx-auto mb-4 opacity-50" />
              <h3 className="text-lg font-medium">No models found</h3>
              <p className="text-muted-foreground mt-1">Try adjusting your filters</p>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
