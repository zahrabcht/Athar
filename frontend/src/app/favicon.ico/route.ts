import { NextResponse } from "next/server";

const SVG_ICON = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">
  <rect width="32" height="32" rx="8" fill="#0F5132"/>
  <polygon points="16,4 28,16 16,28 4,16" fill="none" stroke="#C9A24B" stroke-width="2.2"/>
  <circle cx="16" cy="16" r="3.2" fill="#F4EBDD"/>
</svg>`;

export async function GET() {
  return new NextResponse(SVG_ICON, {
    status: 200,
    headers: {
      "Content-Type": "image/svg+xml",
      "Cache-Control": "public, max-age=86400",
    },
  });
}
