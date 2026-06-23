import { useState } from "react";
import {
  useSubmitFeedback,
  FeedbackInputCategory,
  type FeedbackInputCategory as Category,
} from "@workspace/api-client-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { useToast } from "@/hooks/use-toast";
import { Loader2, Send } from "lucide-react";

const CATEGORY_LABELS: Record<Category, string> = {
  [FeedbackInputCategory.feature]: "Feature request",
  [FeedbackInputCategory.model]: "Model request",
  [FeedbackInputCategory.bug]: "Bug report",
  [FeedbackInputCategory.other]: "General feedback",
};

const CATEGORY_PLACEHOLDERS: Record<Category, string> = {
  [FeedbackInputCategory.feature]:
    "What feature or capability should we add? e.g. a quantization size estimator, a leaderboard, dark/light toggle…",
  [FeedbackInputCategory.model]:
    "Which model should we add? Paste a HuggingFace id or describe it…",
  [FeedbackInputCategory.bug]:
    "What went wrong? Steps to reproduce, what you expected, what happened…",
  [FeedbackInputCategory.other]: "Tell us what's on your mind…",
};

export function FeedbackForm() {
  const [category, setCategory] = useState<Category>(
    FeedbackInputCategory.feature,
  );
  const [message, setMessage] = useState("");
  const [email, setEmail] = useState("");
  const { toast } = useToast();
  const submit = useSubmitFeedback();

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const msg = message.trim();
    if (!msg) return;

    submit.mutate(
      {
        data: {
          category,
          message: msg,
          email: email.trim() || null,
        },
      },
      {
        onSuccess: () => {
          toast({
            title: "Thanks for the feedback!",
            description: "We've received your suggestion and will take a look.",
          });
          setMessage("");
          setEmail("");
          setCategory(FeedbackInputCategory.feature);
        },
        onError: (err: any) => {
          toast({
            title: "Couldn't send feedback",
            description: err?.error || "Something went wrong. Please try again.",
            variant: "destructive",
          });
        },
      },
    );
  };

  return (
    <form onSubmit={handleSubmit} className="space-y-5">
      <div className="space-y-2">
        <Label htmlFor="feedback-category">Type</Label>
        <Select
          value={category}
          onValueChange={(v) => setCategory(v as Category)}
        >
          <SelectTrigger id="feedback-category" className="bg-background">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {(
              Object.values(FeedbackInputCategory) as Category[]
            ).map((value) => (
              <SelectItem key={value} value={value}>
                {CATEGORY_LABELS[value]}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>

      <div className="space-y-2">
        <Label htmlFor="feedback-message">Your suggestion</Label>
        <Textarea
          id="feedback-message"
          placeholder={CATEGORY_PLACEHOLDERS[category]}
          value={message}
          onChange={(e) => setMessage(e.target.value)}
          disabled={submit.isPending}
          rows={6}
          maxLength={4000}
          className="bg-background resize-y"
        />
        <p className="text-xs text-muted-foreground text-right font-mono">
          {message.length}/4000
        </p>
      </div>

      <div className="space-y-2">
        <Label htmlFor="feedback-email">
          Email{" "}
          <span className="text-muted-foreground font-normal">
            (optional — only if you want a reply)
          </span>
        </Label>
        <Input
          id="feedback-email"
          type="email"
          placeholder="you@example.com"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          disabled={submit.isPending}
          className="bg-background"
        />
      </div>

      <Button
        type="submit"
        disabled={!message.trim() || submit.isPending}
        className="w-full sm:w-auto"
      >
        {submit.isPending ? (
          <Loader2 className="w-4 h-4 animate-spin mr-2" />
        ) : (
          <Send className="w-4 h-4 mr-2" />
        )}
        Send feedback
      </Button>
    </form>
  );
}
