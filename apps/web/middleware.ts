import { createServerClient, type CookieOptions } from "@supabase/ssr";
import { NextResponse, type NextRequest } from "next/server";

const AUTH_ROUTES = ["/login", "/signup"];
const PUBLIC_PATHS = ["/_next", "/favicon.ico"];
const ADMIN_PATH_PREFIX = "/admin";

const ADMIN_ROUTE_PERMISSIONS: Array<{ prefix: string; permission: string }> = [
  { prefix: "/admin/users", permission: "user.approve" },
  { prefix: "/admin/roles", permission: "role.manage" },
  { prefix: "/admin/organizations", permission: "org.manage" },
  { prefix: "/admin/teams", permission: "team.manage" },
];

export async function middleware(request: NextRequest) {
  if (PUBLIC_PATHS.some((path) => request.nextUrl.pathname.startsWith(path))) {
    return NextResponse.next();
  }

  const response = NextResponse.next({
    request: {
      headers: request.headers,
    },
  });

  const supabase = createServerClient(
    process.env.NEXT_PUBLIC_SUPABASE_URL!,
    process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY!,
    {
      cookies: {
        get(name: string) {
          return request.cookies.get(name)?.value;
        },
        set(name: string, value: string, options: CookieOptions) {
          response.cookies.set({ name, value, ...options });
        },
        remove(name: string, options: CookieOptions) {
          response.cookies.set({ name, value: "", ...options });
        },
      },
    },
  );

  const {
    data: { user },
  } = await supabase.auth.getUser();

  const isAuthRoute = AUTH_ROUTES.includes(request.nextUrl.pathname);

  if (!user && !isAuthRoute) {
    return NextResponse.redirect(new URL("/login", request.url));
  }

  if (!user) {
    return response;
  }

  const { data: profile } = await supabase
    .from("profiles")
    .select("status,role_id")
    .eq("id", user.id)
    .maybeSingle();

  const isPending = profile?.status === "pending";
  const isPendingRoute = request.nextUrl.pathname === "/pending-approval";

  if (isPending && !isPendingRoute) {
    return NextResponse.redirect(new URL("/pending-approval", request.url));
  }

  if (!isPending && isPendingRoute) {
    return NextResponse.redirect(new URL("/dashboard", request.url));
  }

  if (isAuthRoute) {
    return NextResponse.redirect(new URL("/dashboard", request.url));
  }

  if (request.nextUrl.pathname.startsWith(ADMIN_PATH_PREFIX)) {
    if (!profile?.role_id) {
      return NextResponse.redirect(new URL("/dashboard", request.url));
    }

    const matchedRule = ADMIN_ROUTE_PERMISSIONS.find((rule) =>
      request.nextUrl.pathname.startsWith(rule.prefix),
    );

    const requiredPermission = matchedRule?.permission ?? "role.manage";
    const { data: permissionRow } = await supabase
      .from("role_permissions")
      .select("permission")
      .eq("role_id", profile.role_id)
      .eq("permission", requiredPermission)
      .maybeSingle();

    if (!permissionRow?.permission) {
      return NextResponse.redirect(new URL("/dashboard", request.url));
    }
  }

  return response;
}

export const config = {
  matcher: ["/((?!_next/static|_next/image|favicon.ico).*)"],
};
