import { useState } from "react";
import { Toaster } from "@/components/ui/sonner";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { EvalPage } from "@/pages/EvalPage";
import { SitePage } from "@/pages/SitePage";
import { SitesPage } from "@/pages/SitesPage";

export default function App() {
  const [tab, setTab] = useState<"sites" | "eval">("sites");
  const [site, setSite] = useState<string | null>(null);
  return (
    <div className="min-h-screen bg-muted/30">
      <header className="border-b bg-background">
        <div className="mx-auto flex max-w-7xl items-center gap-6 px-6 py-3">
          <div>
            <p className="text-sm font-semibold">Template scraper</p>
            <p className="text-xs text-muted-foreground">The model writes the recipe once per layout; the runner does the pages</p>
          </div>
          <Tabs value={tab} onValueChange={(v) => { setTab(v as "sites" | "eval"); setSite(null); }}>
            <TabsList>
              <TabsTrigger value="sites">Sites</TabsTrigger>
              <TabsTrigger value="eval">Accuracy and cost</TabsTrigger>
            </TabsList>
          </Tabs>
        </div>
      </header>
      <main className="mx-auto max-w-7xl px-6 py-6">
        {tab === "eval" ? <EvalPage /> : site ? <SitePage id={site} onBack={() => setSite(null)} /> : <SitesPage onOpen={setSite} />}
      </main>
      <Toaster />
    </div>
  );
}
