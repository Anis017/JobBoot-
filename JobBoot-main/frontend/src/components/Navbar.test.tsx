import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { LangProvider } from "@/lib/i18n";
import { Navbar } from "@/components/Navbar";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn() }),
}));

vi.mock("next/link", () => ({
  default: ({ children, href }: { children: React.ReactNode; href: string }) => (
    <a href={href}>{children}</a>
  ),
}));

describe("Navbar", () => {
  it("renders brand name", () => {
    render(
      <LangProvider>
        <Navbar user={null} />
      </LangProvider>
    );
    expect(screen.getByText("JobBoot")).toBeInTheDocument();
  });

  it("shows login/register when logged out", () => {
    render(
      <LangProvider>
        <Navbar user={null} />
      </LangProvider>
    );
    expect(screen.getByText("Connexion")).toBeInTheDocument();
    expect(screen.getByText("Commencer gratuitement")).toBeInTheDocument();
  });
});
