/** Starting points for a new agent. Each one fills sensible values so a user only has to name it. */

export interface AgentTemplate {
  id: string;
  title: string;
  summary: string;
  name: string;
  tone: string;
  welcome: string;
  instructions: string;
  leads: boolean;
  askForContact: boolean;
  keywords: string[];
}

export const TEMPLATES: AgentTemplate[] = [
  {
    id: "support",
    title: "Customer support",
    summary: "Answers questions about orders, policies and how things work. Hands complaints to your team.",
    name: "Support assistant",
    tone: "friendly",
    welcome: "Hi! I can help with orders, delivery, returns and product questions. What do you need?",
    instructions:
      "Help customers solve their problem in as few messages as possible.\n" +
      "When a policy has conditions (time limits, receipts, exceptions), state them all.\n" +
      "If the customer is upset, apologise once and offer to connect them with the team.",
    leads: false,
    askForContact: false,
    keywords: ["refund", "complaint", "legal", "cancel my order", "damaged"],
  },
  {
    id: "sales",
    title: "Sales assistant",
    summary: "Explains products and prices, spots serious buyers and collects their contact details.",
    name: "Sales assistant",
    tone: "professional",
    welcome: "Hello! Looking for something specific? I can explain our products, prices and options.",
    instructions:
      "Find out what the customer needs (use, quantity, budget, timeline) before recommending a product.\n" +
      "Recommend at most two options and explain why each fits.\n" +
      "When the customer seems ready to buy, ask for their name and email so the team can send a quote.",
    leads: true,
    askForContact: true,
    keywords: ["refund", "complaint", "legal"],
  },
  {
    id: "store",
    title: "Online store",
    summary: "Both: product questions, shipping and returns, and flags customers who want to buy in bulk.",
    name: "Store assistant",
    tone: "friendly",
    welcome: "Hi! Ask me about products, sizes, shipping or returns.",
    instructions:
      "Always mention delivery times and shipping costs when they are relevant to the question.\n" +
      "For bulk or wholesale questions, ask for quantity and contact details.",
    leads: true,
    askForContact: true,
    keywords: ["refund", "complaint", "damaged", "cancel my order"],
  },
  {
    id: "services",
    title: "Bookings & services",
    summary: "For clinics, salons, agencies and consultants: services, prices, hours and how to book.",
    name: "Front desk",
    tone: "friendly",
    welcome: "Hello! I can tell you about our services, prices and opening hours.",
    instructions:
      "When someone wants to book, collect their name, phone number and preferred day and time.\n" +
      "Never confirm a booking yourself. Say the team will confirm it.",
    leads: true,
    askForContact: true,
    keywords: ["complaint", "emergency", "cancel"],
  },
];

export const LANGUAGES: { code: string; label: string }[] = [
  { code: "en", label: "English" }, { code: "ur", label: "Urdu" }, { code: "ar", label: "Arabic" },
  { code: "hi", label: "Hindi" }, { code: "es", label: "Spanish" }, { code: "fr", label: "French" },
  { code: "de", label: "German" }, { code: "pt", label: "Portuguese" }, { code: "tr", label: "Turkish" },
];

export const TONES: { value: string; label: string; example: string }[] = [
  { value: "friendly", label: "Friendly", example: "Sure! Shipping takes 3–5 days." },
  { value: "professional", label: "Professional", example: "Standard shipping takes 3–5 business days." },
  { value: "formal", label: "Formal", example: "Orders are delivered within three to five business days." },
  { value: "casual", label: "Casual", example: "Yep, it'll get to you in 3–5 days." },
  { value: "enthusiastic", label: "Enthusiastic", example: "Great choice! It'll be with you in just 3–5 days!" },
];

/** Plain-language strictness levels instead of a raw confidence number. */
export const HANDOFF_LEVELS: { value: number; label: string; hint: string }[] = [
  { value: 0.2, label: "Rarely", hint: "The AI keeps trying unless it has almost nothing to go on." },
  { value: 0.3, label: "Balanced", hint: "Recommended. Hands over when answers keep missing." },
  { value: 0.45, label: "Early", hint: "Hands over as soon as the AI is unsure. More work for your team." },
];

export const INSTRUCTION_SNIPPETS = [
  "Always mention our delivery times when someone asks about a product.",
  "Keep answers under five sentences.",
  "Recommend the annual plan when someone asks about pricing.",
  "Never discuss competitors.",
];
