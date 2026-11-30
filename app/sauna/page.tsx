import { VerticalIndexPage, verticalIndexMetadata } from "@/lib/verticalIndex";

export const metadata = verticalIndexMetadata("sauna");

export default function Page() {
  return <VerticalIndexPage v="sauna" />;
}
