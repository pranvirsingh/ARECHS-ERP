import { NextRequest, NextResponse } from "next/server";

export function middleware(request: NextRequest) {
  // Client-side auth check handles redirects via AuthProvider
  // This middleware just ensures the (app) routes exist
  return NextResponse.next();
}

export const config = {
  matcher: ["/(app)/:path*"],
};
