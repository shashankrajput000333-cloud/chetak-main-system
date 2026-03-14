import { Dice1 as Dice, MessageSquare } from "lucide-react";
import { Card, CardContent } from "@/components/ui/card";

export default function MonteCarloPage() {
  return (
    <div className="space-y-6">
      <h1 className="flex items-center gap-2 text-2xl font-semibold">
        <Dice className="h-6 w-6" /> Monte Carlo Simulation
      </h1>
      <Card>
        <CardContent className="flex flex-col items-center justify-center py-12 text-muted-foreground">
          <MessageSquare className="mb-2 h-8 w-8 opacity-40" />
          <span className="text-sm">Use AI Chat to run Monte Carlo simulations</span>
          <span className="mt-1 text-xs">
            Specify trade P&Ls, number of simulations, initial capital, and ruin threshold via the chat assistant.
          </span>
        </CardContent>
      </Card>
    </div>
  );
}
