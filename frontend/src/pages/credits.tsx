import { Link } from 'react-router'
import credits from '@/assets/dishes/credits.json'
import { PageTitle } from '@/components/states'

const photos = import.meta.glob<string>('/src/assets/dishes/*.webp', { eager: true, import: 'default', query: '?url' })

/** Most of the photos' licences require naming who took them, with a link to the original and the licence. */
export function CreditsPage() {
  return (
    <main className="mx-auto max-w-[80rem] px-4 py-8 sm:px-6">
      <title>Photo credits · Twiggy</title>
      <Link to="/" className="font-semibold underline underline-offset-4">Back to Twiggy</Link>
      <div className="mt-5"><PageTitle>Photo credits</PageTitle></div>
      <p className="mt-3 max-w-prose text-lg">
        These people shared their food photos on Wikimedia Commons and Flickr. We cropped and shrank them. Each
        photo shows the kind of dish, not a restaurant's own version of it.
      </p>
      <ul className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {credits.map(({ file, dish, author, page, licence, licenceUrl }) => (
          <li key={file} className="flex items-center gap-4">
            <img src={photos[`/src/assets/dishes/${file}`]} alt="" loading="lazy" className="size-20 shrink-0 rounded-lg object-cover" />
            <div className="min-w-0 text-[0.95rem]">
              <h2 className="text-base font-bold">{dish}</h2>
              <p className="line-clamp-2">{author}</p>
              <p>
                <a href={page} target="_blank" rel="noreferrer" className="underline underline-offset-4">Original<span className="sr-only"> photo of {dish}</span></a>
                {' · '}
                {licenceUrl
                  ? <a href={licenceUrl} target="_blank" rel="noreferrer" className="underline underline-offset-4">{licence}</a>
                  : licence}
              </p>
            </div>
          </li>
        ))}
      </ul>
    </main>
  )
}
