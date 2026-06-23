import { useState } from "react";
import { useIngestModel } from "@workspace/api-client-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useToast } from "@/hooks/use-toast";
import { Loader2, Database } from "lucide-react";

export function IngestForm() {
  const [hfId, setHfId] = useState("");
  const { toast } = useToast();
  const ingest = useIngestModel();

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    
    if (!hfId.trim()) return;

    ingest.mutate(
      { data: { hf_model_id: hfId.trim() } },
      {
        onSuccess: () => {
          toast({
            title: "Submitted for Review",
            description: `${hfId} has been submitted and is awaiting admin review before appearing in the catalog.`,
          });
          setHfId("");
        },
        onError: (err: any) => {
          if (err?.status === 409) {
            toast({
              title: "Already submitted",
              description: err?.data?.detail || `${hfId.trim()} is already in the catalog or awaiting review.`,
            });
            setHfId("");
            return;
          }
          toast({
            title: "Ingestion Failed",
            description: err?.data?.detail || err?.message || "Failed to start ingestion.",
            variant: "destructive",
          });
        }
      }
    );
  };

  return (
    <form onSubmit={handleSubmit} className="space-y-4">
      <div className="space-y-2">
        <Label htmlFor="hf-id">HuggingFace Model ID</Label>
        <div className="flex gap-2">
          <Input
            id="hf-id"
            placeholder="e.g. meta-llama/Llama-3-8B"
            value={hfId}
            onChange={(e) => setHfId(e.target.value)}
            disabled={ingest.isPending}
            className="flex-1 bg-background"
          />
          <Button type="submit" disabled={!hfId.trim() || ingest.isPending}>
            {ingest.isPending ? (
              <Loader2 className="w-4 h-4 animate-spin mr-2" />
            ) : (
              <Database className="w-4 h-4 mr-2" />
            )}
            Ingest
          </Button>
        </div>
      </div>
    </form>
  );
}
