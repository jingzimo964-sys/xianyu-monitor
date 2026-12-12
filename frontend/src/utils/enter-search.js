export const vEnterSearch = {
  mounted(el, binding) {
    el.__enterSearchHandler__ = binding.value
    el.__enterSearchListener__ = async (event) => {
      if (event.key !== 'Enter' || event.isComposing) {
        return
      }
      if (event.target instanceof HTMLTextAreaElement) {
        return
      }
      event.preventDefault()
      if (typeof el.__enterSearchHandler__ === 'function') {
        await el.__enterSearchHandler__(event)
      }
    }
    el.addEventListener('keydown', el.__enterSearchListener__)
  },
  updated(el, binding) {
    el.__enterSearchHandler__ = binding.value
  },
  unmounted(el) {
    if (el.__enterSearchListener__) {
      el.removeEventListener('keydown', el.__enterSearchListener__)
    }
    delete el.__enterSearchHandler__
    delete el.__enterSearchListener__
  }
}
