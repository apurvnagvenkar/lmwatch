import { useState, useMemo } from "react";
import { 
  useListModels, 
  useListDevices, 
  useCheckModelFit,
  getCheckModelFitQueryKey,
  getListModelsQueryKey
} from "@workspace/api-client-react";
import { Check, X, AlertTriangle, ChevronDown } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectGroup, SelectItem, SelectLabel, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Slider } from "@/components/ui/slider";

export function FitCalculator({ initialModelId }: { initialModelId?: string }) {
  const [modelId, setModelId] = useState<string>(initialModelId || "");
  const [deviceId, setDeviceId] = useState<string>("");
  const [quant, setQuant] = useState<string>("int4");
  const [contextK, setContextK] = useState<number[]>([4]);

  // Load models for dropdown if not provided
  const { data: modelsData } = useListModels(
    { limit: 1000 },
    { query: { enabled: !initialModelId, queryKey: getListModelsQueryKey({ limit: 1000 }) } }
  );
  const { data: devices } = useListDevices();

  const fitParams = {
    model_id: modelId,
    device_id: deviceId,
    quantization: quant as any,
    context_length: contextK[0] * 1024
  };

  const canCheck = !!modelId && !!deviceId;

  const { data: fitResult, isLoading: isChecking } = useCheckModelFit(fitParams, {
    query: {
      enabled: canCheck,
      queryKey: getCheckModelFitQueryKey(fitParams)
    }
  });

  // Group devices
  const groupedDevices = useMemo(() => {
    if (!devices) return {};
    return devices.reduce((acc, dev) => {
      const cat = dev.category;
      if (!acc[cat]) acc[cat] = [];
      acc[cat].push(dev);
      return acc;
    }, {} as Record<string, typeof devices>);
  }, [devices]);

  return (
    <div className="space-y-6">
      <div className="space-y-4">
        {!initialModelId && (
          <div className="space-y-2">
            <Label className="text-xs font-mono text-muted-foreground">1. SELECT MODEL</Label>
            <Select value={modelId} onValueChange={setModelId}>
              <SelectTrigger className="border-primary/20 bg-background focus:ring-primary">
                <SelectValue placeholder="Choose a model..." />
              </SelectTrigger>
              <SelectContent>
                {modelsData?.items.map(m => (
                  <SelectItem key={m.id} value={m.id}>
                    {m.hf_model_id.split('/').pop()} ({m.total_params_b ? `${m.total_params_b}B` : '?'})
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
        )}

        <div className="space-y-2">
          <Label className="text-xs font-mono text-muted-foreground">
            {initialModelId ? "1. SELECT HARDWARE" : "2. SELECT HARDWARE TARGET"}
          </Label>
          <Select value={deviceId} onValueChange={setDeviceId}>
            <SelectTrigger className="border-primary/20 bg-background focus:ring-primary">
              <SelectValue placeholder="Choose a device..." />
            </SelectTrigger>
            <SelectContent>
              {Object.entries(groupedDevices).map(([cat, devs]) => (
                <SelectGroup key={cat}>
                  <SelectLabel className="uppercase">{cat.replace('_', ' ')}</SelectLabel>
                  {devs.map(d => (
                    <SelectItem key={d.id} value={d.id}>
                      {d.name} ({d.memory_gb} GB)
                    </SelectItem>
                  ))}
                </SelectGroup>
              ))}
            </SelectContent>
          </Select>
        </div>

        <div className="grid grid-cols-2 gap-4">
          <div className="space-y-2">
            <Label className="text-xs font-mono text-muted-foreground">QUANTIZATION</Label>
            <Select value={quant} onValueChange={setQuant}>
              <SelectTrigger className="bg-background">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="fp16">FP16 (Unquantized)</SelectItem>
                <SelectItem value="int8">INT8 / Q8_0</SelectItem>
                <SelectItem value="int4">INT4 / Q4_K_M</SelectItem>
              </SelectContent>
            </Select>
          </div>

          <div className="space-y-2">
            <div className="flex justify-between items-center">
              <Label className="text-xs font-mono text-muted-foreground">CONTEXT (K TOKENS)</Label>
              <span className="text-xs font-mono text-primary bg-primary/10 px-1 rounded">{contextK[0]}k</span>
            </div>
            <div className="pt-2 pb-1 px-1">
              <Slider
                value={contextK}
                onValueChange={setContextK}
                min={2}
                max={128}
                step={2}
                className="my-1"
              />
            </div>
          </div>
        </div>
      </div>

      {/* Result Display */}
      <div className={`mt-6 rounded-lg border overflow-hidden transition-all duration-300 ${
        !canCheck ? 'opacity-50 grayscale' : ''
      }`}>
        <div className="bg-secondary/40 p-3 border-b flex justify-between items-center">
          <span className="font-mono text-xs font-bold tracking-wider">FIT ANALYSIS</span>
          {isChecking && <span className="font-mono text-xs text-primary animate-pulse">COMPUTING...</span>}
        </div>
        
        <div className="p-4 bg-background">
          {!canCheck ? (
            <div className="text-center text-sm text-muted-foreground py-4 font-mono">
              SELECT MODEL AND DEVICE TO ANALYZE
            </div>
          ) : fitResult ? (
            <div className="space-y-4">
              <div className="flex items-center gap-3">
                {fitResult.fits ? (
                  <div className="w-12 h-12 rounded-full bg-success/20 flex items-center justify-center text-success border border-success/30 shadow-[0_0_15px_rgba(var(--success),0.2)]">
                    <Check className="w-6 h-6" />
                  </div>
                ) : (
                  <div className="w-12 h-12 rounded-full bg-destructive/20 flex items-center justify-center text-destructive border border-destructive/30 shadow-[0_0_15px_rgba(var(--destructive),0.2)]">
                    <X className="w-6 h-6" />
                  </div>
                )}
                <div>
                  <h3 className={`text-xl font-bold ${fitResult.fits ? 'text-success' : 'text-destructive'}`}>
                    {fitResult.fits ? "YES, IT FITS" : "NO, OUT OF MEMORY"}
                  </h3>
                  <div className="text-sm font-mono text-muted-foreground">
                    Required: <span className="text-foreground">{fitResult.total_gb.toFixed(2)} GB</span> / Available: <span className="text-foreground">{fitResult.device_memory_gb} GB</span>
                  </div>
                </div>
              </div>

              {/* Memory Bar */}
              <div className="space-y-1.5 pt-2">
                <div className="flex justify-between text-xs font-mono mb-1">
                  <span>MEMORY BREAKDOWN</span>
                  <span className={fitResult.fits ? 'text-success' : 'text-destructive'}>
                    {fitResult.fits ? `${fitResult.headroom_gb?.toFixed(1)} GB free` : `${Math.abs(fitResult.headroom_gb || 0).toFixed(1)} GB deficit`}
                  </span>
                </div>
                
                <div className="h-4 bg-secondary rounded-sm overflow-hidden flex w-full relative">
                  {/* Model weights */}
                  <div 
                    className="bg-primary h-full border-r border-background/20" 
                    style={{ width: `${Math.min(100, (fitResult.model_memory_gb / fitResult.device_memory_gb) * 100)}%` }}
                    title={`Weights: ${fitResult.model_memory_gb.toFixed(2)} GB`}
                  />
                  {/* KV Cache */}
                  <div 
                    className="bg-primary/50 h-full" 
                    style={{ width: `${Math.min(100, (fitResult.kv_cache_gb / fitResult.device_memory_gb) * 100)}%` }}
                    title={`KV Cache: ${fitResult.kv_cache_gb.toFixed(2)} GB`}
                  />
                  {/* Overflow marker */}
                  {!fitResult.fits && (
                    <div className="absolute right-0 top-0 bottom-0 w-2 bg-destructive animate-pulse" />
                  )}
                </div>
                
                <div className="flex justify-between text-[10px] text-muted-foreground font-mono px-1">
                  <div className="flex items-center gap-1">
                    <div className="w-2 h-2 bg-primary rounded-sm"></div> Weights
                  </div>
                  <div className="flex items-center gap-1">
                    <div className="w-2 h-2 bg-primary/50 rounded-sm"></div> KV Cache
                  </div>
                </div>
              </div>
              
              {fitResult.notes && (
                <div className="bg-destructive/10 text-destructive text-xs p-2 rounded flex gap-2 items-start mt-4 border border-destructive/20">
                  <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
                  <p>{fitResult.notes}</p>
                </div>
              )}
            </div>
          ) : null}
        </div>
      </div>
    </div>
  );
}
