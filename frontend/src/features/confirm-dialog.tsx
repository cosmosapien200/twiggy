import { TriangleAlert } from 'lucide-react'
import { useState } from 'react'
import {
  AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent, AlertDialogDescription,
  AlertDialogFooter, AlertDialogHeader, AlertDialogTitle,
} from '@/components/ui/alert-dialog'

export type Question =
  | { kind: 'unsafe'; dishName: string; warning: string; inCart: boolean }
  | { kind: 'replace'; from: string; to: string }
  | { kind: 'clear' }
  | { kind: 'cancel-order' }

function wording(question: Question) {
  switch (question.kind) {
    case 'unsafe':
      return {
        title: "This isn't safe for you",
        body: null,
        yes: question.inCart ? 'Keep anyway' : 'Add anyway',
        no: 'Cancel',
      }
    case 'replace':
      return {
        title: `Clear your cart from ${question.from} and start a new one?`,
        body: `You can order from one restaurant at a time. Your new cart will be from ${question.to}.`,
        yes: 'Start new cart',
        no: 'Keep my cart',
      }
    case 'clear':
      return {
        title: 'Clear your cart?',
        body: 'This removes every dish in it.',
        yes: 'Clear cart',
        no: 'Keep my cart',
      }
    case 'cancel-order':
      return {
        title: 'Cancel this order?',
        body: "The restaurant will stop preparing it. You can't undo this.",
        yes: 'Cancel order',
        no: 'Keep order',
      }
  }
}

/** Focus starts on the safe choice, and Escape counts as "no". */
export function ConfirmDialog({
  question,
  onAnswer,
}: {
  question: Question | null
  onAnswer: (yes: boolean) => void
}) {
  // Keep the last wording while the dialog animates out.
  const [shown, setShown] = useState(question)
  if (question && question !== shown) setShown(question)
  if (!shown) return null

  const { title, body, yes, no } = wording(shown)
  const unsafe = shown.kind === 'unsafe' ? shown : null
  return (
    <AlertDialog open={question !== null} onOpenChange={(open) => !open && onAnswer(false)}>
      <AlertDialogContent
        className={unsafe ? 'overflow-hidden border-2 border-unsafe pt-0' : undefined}
      >
        {unsafe && (
          <div className="-mx-6 flex items-center gap-2 bg-unsafe px-6 py-2.5 font-bold text-white">
            <TriangleAlert className="size-5" aria-hidden /> Unsafe
          </div>
        )}
        <AlertDialogHeader className="place-items-start text-left">
          <AlertDialogTitle className="text-xl leading-tight font-bold">{title}</AlertDialogTitle>
          {unsafe ? (
            <AlertDialogDescription asChild className="space-y-2 text-lg text-foreground">
              <div>
                <p className="font-semibold">{unsafe.dishName}</p>
                <p className="font-semibold text-unsafe">{unsafe.warning}.</p>
                <p>{unsafe.inCart ? 'Keep it in your cart anyway?' : 'Add it anyway?'}</p>
              </div>
            </AlertDialogDescription>
          ) : (
            <AlertDialogDescription className="text-base">{body}</AlertDialogDescription>
          )}
        </AlertDialogHeader>
        <AlertDialogFooter className="flex-col">
          <AlertDialogCancel
            size="lg"
            variant={unsafe ? 'default' : 'outline'}
            onClick={() => onAnswer(false)}
          >
            {no}
          </AlertDialogCancel>
          <AlertDialogAction
            size="lg"
            variant={unsafe ? 'outline' : 'default'}
            className={unsafe ? 'border-unsafe text-unsafe hover:bg-unsafe-soft hover:text-unsafe' : ''}
            onClick={() => onAnswer(true)}
          >
            {yes}
          </AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  )
}
