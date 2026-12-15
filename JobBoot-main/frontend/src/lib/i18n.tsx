"use client";

import React, { createContext, useContext, useEffect, useState } from "react";

export type Lang = "fr" | "en";

const DICT = {
  fr: {
    brandTag: "Copilote Carrière",
    navFeatures: "Fonctionnalités",
    navMatchCheck: "Simulateur ATS",
    navPricing: "Tarifs",
    navDashboard: "Tableau de bord",
    navLogin: "Connexion",
    navRegister: "Commencer gratuitement",
    navLogout: "Déconnexion",
    heroBadge: "FR / EN · Alternance, Junior & Confirmé",
    heroTitle: "Postulez moins. Décrochez plus.",
    heroSubtitle:
      "JobBoot centralise les offres qui correspondent vraiment à votre CV, identifie les mots-clés manquants et pré-remplit vos candidatures dans votre navigateur.",
    heroCtaPrimary: "Commencer gratuitement",
    heroCtaSecondary: "Se connecter",
    heroCtaSecondaryDemo: "Tester mon CV",
    feat1Title: "Scoring transparent 0–100%",
    feat1Desc: "Fini le bruit des offres senior ou hors-contrat. Chaque offre est évaluée selon votre niveau, votre stack et vos exclusions.",
    feat2Title: "CV ciblé, lettre & préparation entretien",
    feat2Desc: "Repérez instantanément les mots-clés absents de votre CV, adaptez vos points forts sans rien inventer et préparez les questions clés.",
    feat3Title: "Auto-remplissage Chrome sans risque",
    feat3Desc: "Remplissez Lever, Greenhouse, Ashby, Welcome to the Jungle et LinkedIn Easy Apply en un clic, tout en gardant le contrôle avant envoi.",
    pricingTitle: "Des tarifs simples.",
    pricingSubtitle: "Commencez gratuitement. Passez à Pro ou Turbo uniquement quand vous accélérez.",
    perMonth: "/ mois",
    ownerFreeNote: "Accès Fondateur actif.",
    choosePlan: "Choisir ce plan",
    currentPlan: "Plan actuel",
    loginTitle: "Connexion à JobBoot",
    registerTitle: "Créer un compte JobBoot",
    email: "Email",
    password: "Mot de passe",
    fullName: "Nom complet",
    submitLogin: "Se connecter",
    submitRegister: "Créer mon compte",
    tabJobs: "Offres & IA",
    tabApps: "Candidatures",
    tabProfile: "Profil & CV",
    tabBilling: "Abonnement & Extension",
    tabAdmin: "Admin Fondateur",
    discoverBtn: "Lancer une veille (Scraping)",
    discovering: "Scraping en cours...",
    freshnessBtn: "Vérifier la fraîcheur",
    checkingFreshness: "Vérification...",
    minScore: "Score min",
    searchPlaceholder: "Filtrer titre, entreprise, ville...",
    tailorBtn: "Préparer ma candidature",
    emailApplyBtn: "Postuler par Email",
    saveBtn: "Suivre",
    openOffer: "Voir l'offre",
    uploadCv: "Importer mon CV (PDF)",
    importContext: "Importer un context.json",
    saveProfile: "Enregistrer le profil",
    ownerBadge: "Fondateur — Illimité",
    extKeyLabel: "Clé API Extension Chrome",
    rotateKey: "Régénérer la clé",
    matchSummaryLabel: "Analyse d'adéquation",
    missingKeywordsLabel: "Mots-clés manquants à souligner",
    cvHighlightsLabel: "Puces CV adaptées",
    interviewPrepLabel: "Questions d'entretien probables",
  },
  en: {
    brandTag: "Career Copilot",
    navFeatures: "Features",
    navMatchCheck: "ATS Check",
    navPricing: "Pricing",
    navDashboard: "Dashboard",
    navLogin: "Sign in",
    navRegister: "Start for free",
    navLogout: "Sign out",
    heroBadge: "FR / EN · Internships, Junior & Mid-level",
    heroTitle: "Apply less. Land more.",
    heroSubtitle:
      "JobBoot aggregates offers that actually fit your resume, surfaces missing ATS keywords, and autofills applications right inside your browser.",
    heroCtaPrimary: "Start for free",
    heroCtaSecondary: "Sign in",
    heroCtaSecondaryDemo: "Test my resume",
    feat1Title: "Transparent 0–100% scoring",
    feat1Desc: "No more senior-level noise or wrong contracts. Every offer is scored strictly against your experience, stack, and exclusions.",
    feat2Title: "Tailored resume, letter & interview prep",
    feat2Desc: "Spot missing keywords before you apply, adapt your bullet points truthfully, and prepare for likely interview questions.",
    feat3Title: "Safe Chrome autofill",
    feat3Desc: "One-click autofill across Lever, Greenhouse, Ashby, WTTJ, and LinkedIn Easy Apply—you always review before submitting.",
    pricingTitle: "Simple pricing.",
    pricingSubtitle: "Start free. Upgrade to Pro or Turbo only when you ramp up your search.",
    perMonth: "/ month",
    ownerFreeNote: "Founder access active.",
    choosePlan: "Choose plan",
    currentPlan: "Current plan",
    loginTitle: "Sign in to JobBoot",
    registerTitle: "Create your JobBoot account",
    email: "Email",
    password: "Password",
    fullName: "Full name",
    submitLogin: "Sign in",
    submitRegister: "Create account",
    tabJobs: "Jobs & AI",
    tabApps: "Applications",
    tabProfile: "Profile & CV",
    tabBilling: "Billing & Extension",
    tabAdmin: "Owner Admin",
    discoverBtn: "Run Job Discovery",
    discovering: "Scraping...",
    freshnessBtn: "Check freshness",
    checkingFreshness: "Checking...",
    minScore: "Min score",
    searchPlaceholder: "Filter title, company, city...",
    tailorBtn: "Prepare application",
    emailApplyBtn: "Apply via Email",
    saveBtn: "Track",
    openOffer: "Open job",
    uploadCv: "Upload Resume (PDF)",
    importContext: "Import context.json",
    saveProfile: "Save Profile",
    ownerBadge: "Owner — Unlimited",
    extKeyLabel: "Chrome Extension API Key",
    rotateKey: "Rotate key",
    matchSummaryLabel: "Match summary",
    missingKeywordsLabel: "Missing keywords to highlight",
    cvHighlightsLabel: "Tailored CV bullets",
    interviewPrepLabel: "Likely interview questions",
  },
} as const;

type DictKeys = keyof typeof DICT.fr;

interface LangContextValue {
  lang: Lang;
  setLang: (l: Lang) => void;
  t: (k: DictKeys) => string;
}

const LangContext = createContext<LangContextValue>({
  lang: "fr",
  setLang: () => {},
  t: (k) => DICT.fr[k],
});

export function LangProvider({ children }: { children: React.ReactNode }) {
  const [lang, setLangState] = useState<Lang>("fr");

  useEffect(() => {
    const saved = typeof window !== "undefined" ? localStorage.getItem("jb_lang") : null;
    if (saved === "fr" || saved === "en") {
      setLangState(saved);
    }
  }, []);

  const setLang = (l: Lang) => {
    setLangState(l);
    if (typeof window !== "undefined") {
      localStorage.setItem("jb_lang", l);
    }
  };

  const t = (k: DictKeys) => DICT[lang][k];

  return <LangContext.Provider value={{ lang, setLang, t }}>{children}</LangContext.Provider>;
}

export function useLang() {
  return useContext(LangContext);
}
