import avatar from '../assets/hcmute-avatar-round.png'

/** Round HCMUTE mark, pre-cropped to the logo's own ring so it fills any circle. */
export default function AccountAvatar() {
  return (
    <span className="block size-full overflow-hidden rounded-full bg-white">
      <img src={avatar} alt="Logo HCMUTE" className="block size-full object-cover" draggable={false} />
    </span>
  )
}
