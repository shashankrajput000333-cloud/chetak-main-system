import { Pyramid } from "lucide-react";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { UniverseTab } from "./components/universe-tab";
import { LayersTab } from "./components/layers-tab";
import { FeaturesTab } from "./components/features-tab";
import { ModelsTab } from "./components/models-tab";
import { ReconciliationTab } from "./components/reconciliation-tab";
import { DecayTab } from "./components/decay-tab";
import { SectorsTab } from "./components/sectors-tab";
import { PipelineTab } from "./components/pipeline-tab";

export default function AlphaPyramidPage() {
  return (
    <div className="p-4 space-y-4">
      <div className="flex items-center gap-2">
        <Pyramid size={20} className="text-[var(--color-primary)]" />
        <h1 className="text-lg font-semibold text-[var(--color-text-primary)]">
          Alpha Pyramid
        </h1>
      </div>

      <Tabs defaultValue="universe">
        <TabsList>
          <TabsTrigger value="universe">Universe</TabsTrigger>
          <TabsTrigger value="layers">Layers</TabsTrigger>
          <TabsTrigger value="features">Features</TabsTrigger>
          <TabsTrigger value="models">Models</TabsTrigger>
          <TabsTrigger value="reconciliation">Reconciliation</TabsTrigger>
          <TabsTrigger value="decay">Decay</TabsTrigger>
          <TabsTrigger value="sectors">Sectors</TabsTrigger>
          <TabsTrigger value="pipeline">Pipeline</TabsTrigger>
        </TabsList>

        <TabsContent value="universe">
          <UniverseTab />
        </TabsContent>
        <TabsContent value="layers">
          <LayersTab />
        </TabsContent>
        <TabsContent value="features">
          <FeaturesTab />
        </TabsContent>
        <TabsContent value="models">
          <ModelsTab />
        </TabsContent>
        <TabsContent value="reconciliation">
          <ReconciliationTab />
        </TabsContent>
        <TabsContent value="decay">
          <DecayTab />
        </TabsContent>
        <TabsContent value="sectors">
          <SectorsTab />
        </TabsContent>
        <TabsContent value="pipeline">
          <PipelineTab />
        </TabsContent>
      </Tabs>
    </div>
  );
}
