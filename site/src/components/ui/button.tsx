import { Slot } from '@radix-ui/react-slot'
import { cva, type VariantProps } from 'class-variance-authority'
import type { ComponentProps } from 'react'
import { cn } from '@/lib/cn'

const variants = cva(
  'inline-flex shrink-0 items-center justify-center gap-2 rounded-full font-semibold whitespace-nowrap transition-colors disabled:cursor-default disabled:opacity-50',
  {
    variants: {
      variant: {
        primary: 'bg-primary text-on-primary',
        outline: 'border border-line hover:bg-card',
        ghost: 'hover:bg-card',
      },
      size: { md: 'min-h-11 px-4 text-sm', icon: 'size-11' },
    },
    defaultVariants: { variant: 'outline', size: 'md' },
  },
)

export function Button({ className, variant, size, asChild = false, ...props }: ComponentProps<'button'> & VariantProps<typeof variants> & { asChild?: boolean }) {
  const Tag = asChild ? Slot : 'button'
  return <Tag type={asChild ? undefined : 'button'} className={cn(variants({ variant, size }), className)} {...props} />
}
