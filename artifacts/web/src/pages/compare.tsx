import { useState, Fragment } from "react";
import { useListModels, useCompareModels } from "@workspace/api-client-react";
import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Command, CommandEmpty, CommandGroup, CommandInput, CommandItem, CommandList } from "@/components/ui/command";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Skeleton } from "@/components/ui/skeleton";
import { Plus, X, ShieldCheck, FileQuestion, ChevronsUpDown } from "lucide-react";
import { Link } from "wouter";

export function Compare() {
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [pickerOpen, setPickerOpen] = useState(false);
  const { data: modelsData, isLoading: modelsLoading } = useListModels({ limit: 1000 });
  const compare = useCompareModels();

  const addModel = (id: string) => {
    if (selectedIds.includes(id) || selectedIds.length >= 4) return;
    const newIds = [...selectedIds, id];
    setSelectedIds(newIds);
    if (newIds.length >= 2) {
      compare.mutate({ data: { model_ids: newIds } });
    }
  };

  const removeModel = (id: string) => {
    const newIds = selectedIds.filter((m) => m !== id);
    setSelectedIds(newIds);
    if (newIds.length >= 2) {
      compare.mutate({ data: { model_ids: newIds } });
    }
  };

  const clearAll = () => {
    setSelectedIds([]);
  };

  return (
    <div className="space-y-6 pb-12">
      <div className="border-b pb-6">
        <h1 className="text-3xl font-bold tracking-tight">Compare Specs</h1>
        <p className="text-muted-foreground mt-1">Select 2 to 4 models to compare side-by-side.</p>
      </div>

      <div className="bg-card/40 p-6 rounded-lg border">
        <div className="flex flex-col md:flex-row gap-4 items-end md:items-center justify-between">
          <div className="flex-1 w-full flex flex-col md:flex-row gap-4">
            <div className="w-full md:w-[300px]">
              <Popover open={pickerOpen} onOpenChange={setPickerOpen}>
                <PopoverTrigger asChild>
                  <Button
                    variant="outline"
                    role="combobox"
                    aria-expanded={pickerOpen}
                    disabled={selectedIds.length >= 4 || modelsLoading}
                    className="w-full justify-between font-normal text-muted-foreground"
                  >
                    {selectedIds.length >= 4 ? "Maximum 4 models selected" : "Add model to compare..."}
                    <ChevronsUpDown className="ml-2 h-4 w-4 shrink-0 opacity-50" />
                  </Button>
                </PopoverTrigger>
                <PopoverContent className="w-[var(--radix-popover-trigger-width)] p-0" align="start">
                  <Command>
                    <CommandInput placeholder="Search by name or author..." />
                    <CommandList>
                      <CommandEmpty>No models found.</CommandEmpty>
                      <CommandGroup>
                        {modelsData?.items
                          .filter((m) => !selectedIds.includes(m.id))
                          .map((m) => (
                            <CommandItem
                              key={m.id}
                              value={m.hf_model_id}
                              onSelect={() => {
                                addModel(m.id);
                                setPickerOpen(false);
                              }}
                            >
                              <span className="truncate">{m.hf_model_id.split('/').pop()}</span>
                              <span className="ml-auto pl-2 text-xs font-mono text-muted-foreground truncate max-w-[45%]">
                                {m.author}
                              </span>
                            </CommandItem>
                          ))}
                      </CommandGroup>
                    </CommandList>
                  </Command>
                </PopoverContent>
              </Popover>
            </div>
            {selectedIds.length > 0 && (
              <Button variant="ghost" onClick={clearAll} className="shrink-0">
                Clear All
              </Button>
            )}
          </div>
        </div>

        {selectedIds.length > 0 && (
          <div className="flex flex-wrap gap-2 mt-4">
            {selectedIds.map((id) => {
              const m = modelsData?.items.find((x) => x.id === id);
              return (
                <div key={id} className="flex items-center gap-2 bg-secondary px-3 py-1.5 rounded border">
                  <span className="font-mono text-sm">{m?.hf_model_id.split('/').pop() || id}</span>
                  <button onClick={() => removeModel(id)} className="text-muted-foreground hover:text-destructive">
                    <X className="w-4 h-4" />
                  </button>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {selectedIds.length < 2 && (
        <div className="py-24 text-center border border-dashed rounded-lg bg-card/10">
          <Plus className="w-12 h-12 text-muted-foreground mx-auto mb-4 opacity-50" />
          <h3 className="text-lg font-medium">Select models to compare</h3>
          <p className="text-muted-foreground">Choose at least two models to view their comparison table.</p>
        </div>
      )}

      {selectedIds.length >= 2 && compare.isPending && (
        <div className="space-y-4">
          <Skeleton className="h-12 w-full" />
          <Skeleton className="h-[600px] w-full" />
        </div>
      )}

      {selectedIds.length >= 2 && compare.data && !compare.isPending && (
        <div className="border rounded-lg overflow-x-auto">
          <Table>
            <TableHeader className="bg-secondary/40">
              <TableRow>
                <TableHead className="w-[200px] font-mono">ATTRIBUTE</TableHead>
                {compare.data.models.map((m) => (
                  <TableHead key={m.id} className="min-w-[200px]">
                    <div className="font-bold text-foreground">
                      <Link href={`/models/${m.id}`} className="hover:text-primary">
                        {m.hf_model_id.split('/').pop()}
                      </Link>
                    </div>
                    <div className="text-xs font-mono font-normal text-muted-foreground truncate">
                      {m.author}
                    </div>
                  </TableHead>
                ))}
              </TableRow>
            </TableHeader>
            <TableBody>
              {Object.entries(
                compare.data.rows.reduce((acc, row) => {
                  if (!acc[row.category]) acc[row.category] = [];
                  acc[row.category].push(row);
                  return acc;
                }, {} as Record<string, typeof compare.data.rows>)
              ).map(([category, rows]) => (
                <Fragment key={category}>
                  <TableRow className="bg-primary/5 hover:bg-primary/5">
                    <TableCell colSpan={compare.data!.models.length + 1} className="font-bold uppercase tracking-widest text-xs text-primary pt-6 pb-2">
                      {category}
                    </TableCell>
                  </TableRow>
                  {rows.map((row, i) => (
                    <TableRow key={`${category}-${i}`}>
                      <TableCell className="font-mono text-xs text-muted-foreground">{row.attribute}</TableCell>
                      {compare.data!.models.map((m) => {
                        const cell = row.values.find((v) => v.model_id === m.id);
                        return (
                          <TableCell key={m.id}>
                            {cell?.unavailable || !cell?.display_value ? (
                              <span className="text-muted-foreground italic text-sm">not available</span>
                            ) : (
                              <div className="flex flex-col gap-1">
                                <span className="font-medium text-sm">{cell.display_value}</span>
                                {cell.source && (
                                  <div className="flex items-center gap-1 opacity-70">
                                    {cell.verified ? (
                                      <ShieldCheck className="w-3 h-3 text-success" />
                                    ) : (
                                      <FileQuestion className="w-3 h-3 text-warning" />
                                    )}
                                    <span className="text-[9px] font-mono text-muted-foreground truncate max-w-[150px]">
                                      {cell.source}
                                    </span>
                                  </div>
                                )}
                              </div>
                            )}
                          </TableCell>
                        );
                      })}
                    </TableRow>
                  ))}
                </Fragment>
              ))}
            </TableBody>
          </Table>
        </div>
      )}
    </div>
  );
}
