"use client";

import { useParams, useRouter } from "next/navigation";
import { PageHeader } from "@/components/PageHeader";
import { DraftWorkbench } from "@/components/DraftWorkbench";

export default function DraftsPage() {
  const params = useParams();
  const router = useRouter();
  if (!params) return null;
  const id = Number(params.id);

  return (
    <div className="grid gap-4">
      <PageHeader
        title="草稿工作台"
        description="以「草稿」为中心：中文、英文可分别编辑，英文可并存多份；随时导出交上级书面审核。"
        onBack={() => router.push(`/dashboard/steven/tenders/${id}`)}
      />
      <DraftWorkbench
        tenderId={id}
        showGenerate
        onBack={() => router.push(`/dashboard/steven/tenders/${id}`)}
      />
    </div>
  );
}
