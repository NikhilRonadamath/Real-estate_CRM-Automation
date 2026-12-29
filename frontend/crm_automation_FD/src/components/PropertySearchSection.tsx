import { Send } from 'lucide-react'

const WHATSAPP_MESSAGE = "Hi, I'm looking to buy a property. Can you help me find one?"

function getWhatsAppUrl(): string | null {
  const rawNumber =
    import.meta.env.VITE_WHATSAPP_NUMBER ??
    import.meta.env.VITE_TWILIO_WHATSAPP_FROM ??
    ''

  if (!rawNumber) {
    return null
  }

  // Strip the 'whatsapp:' prefix and any leading '+' so the wa.me deep link works.
  const cleanNumber = rawNumber.replace(/^(whatsapp:)?\+?/, '')

  if (!cleanNumber) {
    return null
  }

  const encodedMessage = encodeURIComponent(WHATSAPP_MESSAGE)
  return `https://wa.me/${cleanNumber}?text=${encodedMessage}`
}

export default function PropertySearchSection() {
  const whatsappUrl = getWhatsAppUrl()

  if (!whatsappUrl) {
    return (
      <section className="mt-10 sm:mt-16">
        <div className="mx-auto max-w-3xl px-4">
          <div
            role="status"
            className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800"
          >
            WhatsApp number not configured. Add{' '}
            <code>VITE_WHATSAPP_NUMBER</code> to your frontend
            <code>.env.local</code> (for example,{' '}
            <code>VITE_WHATSAPP_NUMBER=14155238886</code>) using the
            Twilio WhatsApp-enabled number from your backend configuration.
          </div>
        </div>
      </section>
    )
  }

  return (
    <section className="mt-10 sm:mt-16">
      <div className="mx-auto max-w-3xl px-4">
        <div className="rounded-2xl border border-slate-200 bg-white shadow-sm overflow-hidden">
          <div className="px-6 py-8 sm:px-12 sm:py-12">
            <div className="sm:flex sm:items-center sm:justify-between">
              <div className="space-y-3 sm:text-left">
                <div className="inline-flex items-center gap-2 rounded-full bg-green-50 px-3 py-1 text-xs font-semibold text-green-700">
                  <Send size={14} />
                  AI-powered property assistant
                </div>
                <h2 className="text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">
                  Looking for Flats, Villas, or Properties?
                </h2>
                <p className="mt-3 max-w-xl text-sm leading-6 text-slate-500">
                  Find your ideal property with our AI-powered property
                  assistant. Start a conversation on WhatsApp.
                </p>
              </div>
              <div className="mt-6 sm:mt-0">
                <a
                  href={whatsappUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="flex w-full sm:w-auto items-center justify-center gap-2 rounded-lg bg-green-600 px-5 py-3.5 text-sm font-semibold text-white transition hover:bg-green-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-green-600 focus-visible:ring-offset-2"
                >
                  <Send size={17} />
                  Chat on WhatsApp
                </a>
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  )
}
