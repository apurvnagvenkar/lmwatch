import { Link } from "wouter";
import { ModelSummary } from "@workspace/api-client-react";
import { Card, CardContent, CardFooter, CardHeader } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Cpu, HardDrive, Download, Scale, Lock } from "lucide-react";

export function ModelCard({ model }: { model: ModelSummary }) {
  // Format numbers nicely
  const formatParams = (b?: number | null) => {
    if (!b) return "N/A";
    return b >= 1 ? `${b.toFixed(1)}B` : `${(b * 1000).toFixed(0)}M`;
  };

  const isMoE = model.architecture_type === "moe";
  
  return (
    <Link href={`/models/${model.id}`} className="group block h-full">
    <Card className="flex flex-col h-full hover:border-primary/50 transition-colors bg-card/40 backdrop-blur overflow-hidden cursor-pointer">
      <CardHeader className="pb-3 border-b bg-secondary/20 p-4">
        <div className="flex justify-between items-start mb-2">
          <div className="text-xs font-mono text-muted-foreground truncate max-w-[70%]">
            {model.author || "Unknown"}
          </div>
          <div className="flex items-center gap-1 shrink-0">
            {model.gated && (
              <Badge variant="outline" className="bg-warning/10 text-warning border-warning/20 text-[10px] px-1.5 py-0">
                <Lock className="w-2.5 h-2.5 mr-0.5" /> Gated
              </Badge>
            )}
            {isMoE && (
              <Badge variant="outline" className="bg-primary/10 text-primary border-primary/20 text-[10px] px-1.5 py-0">
                MoE
              </Badge>
            )}
          </div>
        </div>
        <h3 className="font-bold text-lg leading-tight group-hover:text-primary transition-colors line-clamp-2" title={model.hf_model_id}>
          {model.hf_model_id.split('/').pop()}
        </h3>
      </CardHeader>
      
      <CardContent className="p-4 flex-1">
        <div className="grid grid-cols-2 gap-y-4 gap-x-2 text-sm">
          <div className="space-y-1">
            <div className="flex items-center text-muted-foreground text-xs font-mono">
              <Cpu className="w-3 h-3 mr-1" />
              {isMoE ? "ACTIVE PARAMS" : "PARAMS"}
            </div>
            <div className="font-medium">
              {formatParams(isMoE ? model.active_params_b : model.total_params_b)}
            </div>
            {isMoE && model.total_params_b && (
              <div className="text-[10px] text-muted-foreground">
                ({formatParams(model.total_params_b)} total)
              </div>
            )}
          </div>
          
          <div className="space-y-1">
            <div className="flex items-center text-muted-foreground text-xs font-mono">
              <HardDrive className="w-3 h-3 mr-1" />
              MIN MEMORY
            </div>
            <div className="font-medium flex items-center gap-1">
              {model.memory_int4_gb ? `${model.memory_int4_gb.toFixed(1)} GB` : "N/A"}
              <span className="text-[10px] text-muted-foreground font-mono bg-secondary px-1 rounded">INT4</span>
            </div>
          </div>
          
          <div className="space-y-1">
            <div className="flex items-center text-muted-foreground text-xs font-mono">
              <Scale className="w-3 h-3 mr-1" />
              CONTEXT
            </div>
            <div className="font-medium">
              {model.max_context_length ? `${(model.max_context_length / 1000).toFixed(0)}k` : "N/A"}
            </div>
          </div>
          
          <div className="space-y-1">
            <div className="flex items-center text-muted-foreground text-xs font-mono">
              <Download className="w-3 h-3 mr-1" />
              DOWNLOADS
            </div>
            <div className="font-medium">
              {model.downloads > 1000000 
                ? `${(model.downloads / 1000000).toFixed(1)}M` 
                : model.downloads > 1000 
                  ? `${(model.downloads / 1000).toFixed(1)}k`
                  : model.downloads}
            </div>
          </div>
        </div>
      </CardContent>
      
      {model.available_formats && model.available_formats.length > 0 && (
        <CardFooter className="p-3 border-t bg-secondary/10 flex flex-wrap gap-1.5">
          {model.available_formats.slice(0, 3).map(format => (
            <Badge key={format} variant="secondary" className="text-[10px] py-0 px-1.5 bg-background border border-border/50">
              {format}
            </Badge>
          ))}
          {model.available_formats.length > 3 && (
            <Badge variant="secondary" className="text-[10px] py-0 px-1.5 bg-background border border-border/50">
              +{model.available_formats.length - 3}
            </Badge>
          )}
        </CardFooter>
      )}
    </Card>
    </Link>
  );
}
