import { FeedbackForm } from "@/components/feedback-form";
import { Card, CardContent } from "@/components/ui/card";
import { MessageSquarePlus, Lightbulb, Boxes, Bug } from "lucide-react";

const IDEAS = [
  {
    icon: Lightbulb,
    title: "Feature ideas",
    text: "New tools, charts, filters, or anything that would make discovery easier.",
  },
  {
    icon: Boxes,
    title: "Models to add",
    text: "Spotted a small model we're missing? Tell us which one to ingest next.",
  },
  {
    icon: Bug,
    title: "Bugs & rough edges",
    text: "Something broken or confusing? Let us know so we can fix it.",
  },
];

export function Feedback() {
  return (
    <div className="max-w-3xl mx-auto space-y-8">
      <div className="space-y-3">
        <div className="inline-flex items-center gap-2 text-primary text-xs font-mono uppercase tracking-widest">
          <MessageSquarePlus className="w-4 h-4" />
          Shape what's next
        </div>
        <h1 className="text-3xl md:text-4xl font-bold tracking-tight">
          What should we add?
        </h1>
        <p className="text-muted-foreground max-w-2xl">
          This site is built around what people actually want to find and deploy
          on the edge. Tell us what to build, which models to track, or what's
          getting in your way.
        </p>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        {IDEAS.map((idea) => (
          <div
            key={idea.title}
            className="p-4 rounded-md bg-secondary/40 border space-y-2"
          >
            <idea.icon className="w-5 h-5 text-primary" />
            <h3 className="font-semibold text-sm">{idea.title}</h3>
            <p className="text-xs text-muted-foreground leading-relaxed">
              {idea.text}
            </p>
          </div>
        ))}
      </div>

      <Card>
        <CardContent className="pt-6">
          <FeedbackForm />
        </CardContent>
      </Card>
    </div>
  );
}
