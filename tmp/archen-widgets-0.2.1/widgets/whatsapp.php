<?php
defined( 'ABSPATH' ) || exit;

class AW_Whatsapp extends AW_Base {
	public function get_name() { return 'aw-whatsapp'; }
	public function get_title() { return 'آرچن: دکمه‌ی شناور واتساپ'; }
	public function get_icon() { return 'eicon-commenting-o'; }
	protected function register_controls() {
		$this->sec();
		$this->txt( 'msg', 'پیام پیش‌فرض', 'سلام، از سایت مبل آرچن پیام می‌دم.', 'area', [ 'description' => 'شماره از «تنظیمات › عمومی › شماره‌ی واتساپ آرچن» خوانده می‌شود.' ] );
		$this->end_controls_section();
	}
	protected function render() {
		$s = $this->get_settings_for_display();
		echo '<div class="aw"><a class="wa-f" href="' . esc_url( aw_wa( $s['msg'] ) ) . '" target="_blank" rel="noopener" aria-label="گفتگو در واتساپ">' . $this->wa_icon() . '</a></div>'; // phpcs:ignore
	}
}
