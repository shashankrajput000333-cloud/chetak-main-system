import { Brain } from "lucide-react";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { PipelineStatusTab } from "./components/pipeline-status-tab";
import { DriftMonitorTab } from "./components/drift-monitor-tab";
import { ModelsTab } from "./components/models-tab";
import { BattlePlanTab } from "./components/battle-plan-tab";

export default function MLPage() {
  return (
    <div className="p-4 space-y-4">
      <div className="flex items-center gap-2">
        <Brain size={20} className="text-[var(--color-primary)]" />
        <h1 className="text-lg font-semibold text-[var(--color-text-primary)]">
          ML Pipeline
        </h1>
      </div>

      <Tabs defaultValue="status">
        <TabsList>
          <TabsTrigger value="status">Pipeline Status</TabsTrigger>
          <TabsTrigger value="drift">Drift Monitor</TabsTrigger>
          <TabsTrigger value="models">Models</TabsTrigger>
          <TabsTrigger value="battle">Battle Plan</TabsTrigger>
        </TabsList>

        <TabsContent value="status">
          <PipelineStatusTab />
        </TabsContent>
        <TabsContent value="drift">
          <DriftMonitorTab />
        </TabsContent>
        <TabsContent value="models">
          <ModelsTab />
        </TabsContent>
        <TabsContent value="battle">
          <BattlePlanTab />
        </TabsContent>
      </Tabs>
    </div>
  );
}
