<?php
defined( 'ABSPATH' ) || exit;
use Elementor\Repeater;
use Elementor\Controls_Manager as CM;

class AW_Steps extends AW_Base {
	public function get_name() { return 'aw-steps'; }
	public function get_title() { return 'آرچن: روند سفارش'; }
	public function get_icon() { return 'eicon-number-field'; }
	protected function register_controls() {
		$this->sec();
		$this->head_controls( 'process', 'روند سفارش', 'از <em>کارگاه</em> تا خانه‌ی شما' );
		$r = new Repeater();
		$r->add_control( 'title', [ 'label' => 'عنوان', 'type' => CM::TEXT, 'default' => '' ] );
		$r->add_control( 'text', [ 'label' => 'توضیح', 'type' => CM::TEXTAREA, 'default' => '' ] );
		$this->rep( 'items', 'مرحله‌ها', $r, [
			[ 'title' => 'انتخاب مدل', 'text' => 'از سایت یا با بازدید از کارگاه کوهسار' ],
			[ 'title' => 'پارچه و ابعاد', 'text' => 'رنگ، جنس پارچه، پایه و اندازه‌ی دلخواه' ],
			[ 'title' => 'ساخت در کارگاه', 'text' => 'اسکلت، فوم و رویه‌کوبی در کارگاه آرچن' ],
			[ 'title' => 'ارسال و تحویل', 'text' => 'هماهنگی زمان ارسال و تحویل درب منزل' ],
		], '{{{ title }}}' );
		$this->end_controls_section();
	}
	protected function render() {
		$s = $this->get_settings_for_display();
		echo '<div class="aw"><section class="process"' . $this->anchor( $s ) . '><div class="in">'; // phpcs:ignore
		$this->head( $s );
		echo '<ol class="steps">';
		foreach ( array_values( (array) $s['items'] ) as $i => $it ) {
			echo '<li class="rv" style="transition-delay:' . (int) ( $i * 110 ) . 'ms"><b>' . esc_html( $it['title'] ) . '</b><span>' . esc_html( $it['text'] ) . '</span></li>';
		}
		echo '</ol></div></section></div>';
	}
}
