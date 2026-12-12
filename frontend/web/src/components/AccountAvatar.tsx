import avatar from '../assets/hcmute-avatar.png'

export default function AccountAvatar() {
  return <span className="relative block size-full overflow-hidden rounded-full bg-white">
    <img src={avatar} alt="Logo HCMUTE" className="absolute top-[-14%] left-[-12%] h-[145%] w-[125%] max-w-none object-contain" />
  </span>
}
