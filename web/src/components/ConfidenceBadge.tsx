import { CircleAlert, CircleCheck, CircleDot } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import type { Confidence } from "@/lib/types";

const config = {
  high: { label: "High confidence", variant: "default", Icon: CircleCheck },
  medium: { label: "Medium confidence", variant: "outline", Icon: CircleDot },
  low: { label: "Low confidence", variant: "dashed", Icon: CircleAlert },
} as const;

export default function ConfidenceBadge({ confidence }: { confidence: Confidence }) {
  const { label, variant, Icon } = config[confidence];
  return (
    <Badge variant={variant}>
      <Icon className="h-3.5 w-3.5" aria-hidden="true" />
      {label}
    </Badge>
  );
}
